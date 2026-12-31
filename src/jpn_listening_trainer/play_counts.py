"""Work out how many plays of the audio it took to transcribe each kana.

The transcription page logs what happened in a segment, in order:

* ``{"type": "play", "seq", "text"}``: a play started, with the transcription at that time.
  ``seq`` identifies the entry in the segment's ``plays`` that has the part which was heard.
* ``{"type": "edit", "pos", "removed", "inserted", "play", "audio_ms"}``: the transcription changed.
  If audio was playing, ``play`` is its ``seq`` and ``audio_ms`` how far it had got.
* ``{"type": "lock", "text"}``: the transcription was submitted.

Replaying the edits tells us when each kana of the final transcription was typed, even if the same
kana occurs several times or a gap before it was filled in later. A kana that was deleted and typed
again counts from when it was last typed.
"""
from typing import List, Optional, Sequence, Tuple

from jpn_listening_trainer.mora_timing import reading_morae

# How far outside of a play a mora can be and still count as heard
DEFAULT_TOLERANCE_MS = 100

# For plays from before the page logged `resumes`: audio that starts at most this far after where it was
# paused is a continuation of the same play. The logged positions are typically 30-70ms apart.
RESUME_GAP_MS = 150


def replay_edits(log: List[dict], transcription: str) -> List[int]:
    """Index of the log entry that typed each character of the transcription."""
    text = ''
    typed_by: List[int] = []
    for i, entry in enumerate(log):
        if entry['type'] == 'edit':
            pos, removed, inserted = entry['pos'], entry['removed'], entry['inserted']
            if not 0 <= pos <= len(text) or text[pos:pos + len(removed)] != removed:
                raise ValueError(f'log entry {i} does not fit the transcription at that point')
            text = text[:pos] + inserted + text[pos + len(removed):]
            typed_by[pos:pos + len(removed)] = [i] * len(inserted)
        elif entry['text'] != text:
            raise ValueError(f'log entry {i} has a different transcription than the edits before it')
    if text != transcription:
        raise ValueError('the logged edits do not produce the transcription')
    return typed_by


def _heard_before(log: List[dict], plays: List[dict], index: int) -> List[Tuple[int, int]]:
    """The spans of audio that were heard before a log entry, one for each play.

    A play that was paused and resumed without seeking, or had its speed changed, is one span. The
    page logs which play it continues as ``resumes``; for older logs this goes by the positions.
    """
    by_seq = {p['seq']: p for p in plays}
    current = log[index] if index < len(log) else {}
    spans = []
    for entry in log[:index]:
        play = by_seq.get(entry['seq']) if entry['type'] == 'play' else None
        if play is None:  # nothing was heard, e.g. it was paused right away
            continue
        start, end = play['start_ms'], play['end_ms']
        if current.get('play') == play['seq']:
            end = min(end, max(start, current['audio_ms']))
        spans.append((start, end, play))

    merged = []
    previous = None
    for start, end, play in spans:
        if previous is None:
            continues = False
        elif 'resumes' in play:
            continues = play['resumes'] == previous['seq']
        else:
            continues = (
                previous.get('reason') in ('paused', 'rate_change')
                and 0 <= start - merged[-1][1] <= RESUME_GAP_MS
            )
        if continues:
            merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
        previous = play
    return merged


def count_plays(
    reading: str,
    transcription: str,
    log: List[dict],
    plays: List[dict],
    mora_timings: Optional[Sequence[Sequence[float]]] = None,
    tolerance_ms: float = DEFAULT_TOLERANCE_MS,
) -> dict:
    """Count the plays needed for each kana of a transcription, and for those missing from it.

    Correct kana have the plays up to when they were typed. Incorrect, extra and missing ones have
    all plays up to the end of the log, and ``correct`` set to False.

    ``plays`` only counts plays that included the kana, going by ``mora_timings`` (the start and end
    in ms of each mora of the reading). It's None without timings. ``segment_plays`` counts plays of
    any part of the segment.
    """
    from jpn_listening_trainer.alignment import _alignfilter, align, get_mora

    typed_by = replay_edits(log, transcription)
    ref = reading_morae(reading)
    if mora_timings is not None and len(mora_timings) != len(ref):
        raise ValueError(f'there are {len(mora_timings)} mora timings for {len(ref)} morae')

    hyp = []  # (mora, position in the transcription)
    position = 0
    for mora in get_mora(transcription):
        if _alignfilter([mora]):
            hyp.append((mora, position))
        position += len(mora)

    def midpoint(ref_index: int, extra: bool) -> Optional[float]:
        if not mora_timings:
            return None
        if not extra:
            return sum(mora_timings[ref_index]) / 2
        # Not in the audio, so use the point between the morae that it was typed between
        before = mora_timings[max(ref_index - 1, 0)]
        after = mora_timings[min(ref_index, len(ref) - 1)]
        if ref_index == 0:
            return after[0]
        return before[1] if ref_index == len(ref) else (before[1] + after[0]) / 2

    result = []

    def add(op: str, ref_index: int, hyp_index: Optional[int]):
        mora, pos = hyp[hyp_index] if hyp_index is not None else (None, None)
        until = max(typed_by[pos:pos + len(mora)]) if op == 'equal' else len(log)
        spans = _heard_before(log, plays, until)
        middle = midpoint(ref_index, op == 'insert')
        result.append({
            'kana': mora,
            'position': pos,
            'reference_kana': None if op == 'insert' else ref[ref_index],
            'reference_index': None if op == 'insert' else ref_index,
            'op': op,
            'correct': op == 'equal',
            'plays': None if middle is None else sum(
                start - tolerance_ms <= middle <= end + tolerance_ms for start, end in spans
            ),
            'segment_plays': len(spans),
        })

    blocks, _ = align(ref, [mora for mora, _ in hyp])
    r = h = 0
    for ref_block, hyp_block in blocks:
        if not ref_block:
            for i in range(len(hyp_block)):
                add('insert', r, h + i)
        elif not hyp_block:
            for i in range(len(ref_block)):
                add('delete', r + i, None)
        else:  # blocks with both sides always have the same length
            op = 'equal' if ref_block == hyp_block else 'substitute'
            for i in range(len(ref_block)):
                add(op, r + i, h + i)
        r += len(ref_block)
        h += len(hyp_block)

    return {'tolerance_ms': tolerance_ms, 'morae': result}
