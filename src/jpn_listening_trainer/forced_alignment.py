"""Find where to split dialog audio into segments using ElevenLabs forced alignment.

The timings returned with the generated dialog can be off by several morae. Here the
normalized text of each segment is aligned against the finished audio instead.
"""
import json
import os
import re
from bisect import bisect_left
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

from dotenv import load_dotenv
from elevenlabs.client import ElevenLabs
from pydub import AudioSegment

from jpn_listening_trainer.models import Exercise

# Audio tags such as [hesitant] direct the voice but are never spoken
AUDIO_TAG = re.compile(r'\[[^\[\]]*\]')

# Extra audio to keep around each segment. The alignment tends to start around 100ms late,
# after soft initial consonants.
PADDING_MS = 150


@dataclass
class SegmentTiming:
    turn: int
    segment: int
    text: str
    tts_start: float
    tts_end: float
    # None when the segment has nothing to align (e.g. it is only an audio tag)
    aligned_start: Optional[float] = None
    aligned_end: Optional[float] = None
    # The timed characters of the forced alignment
    characters: List[dict] = field(default_factory=list)


def get_segments(exercise: Exercise, timings: dict, turn_id: Optional[int] = None) -> List[SegmentTiming]:
    """Find each segment's normalized text and original timing in the generation's timing data."""
    original = timings['alignment']
    normalized = timings.get('normalized_alignment') or original
    voice_segments = timings.get('voice_segments')
    if voice_segments is None and turn_id is None and len(exercise.dialog) > 1:
        raise ValueError('The timing file covers a single turn; specify which one with --turn-id')

    original_starts = original['character_start_times_seconds']
    normalized_starts = normalized['character_start_times_seconds']
    same_text = original['characters'] == normalized['characters']

    def to_normalized(index: int) -> int:
        # When normalization changed the text, time is all the two versions have in common
        if same_text:
            return index
        if index >= len(original_starts):
            return len(normalized_starts)
        return bisect_left(normalized_starts, original_starts[index])

    result = []
    for turn_index, turn in enumerate(exercise.dialog):
        if turn_id is not None and turn_index != turn_id:
            continue
        start = voice_segments[turn_index]['character_start_index'] if voice_segments else 0
        for segment_index, segment in enumerate(turn.segments):
            end = start + len(segment)
            found = ''.join(original['characters'][start:end])
            if found != segment:
                raise ValueError(
                    f'Turn {turn_index} segment {segment_index} does not match the timing file: '
                    f'expected {segment!r}, found {found!r}'
                )
            result.append(SegmentTiming(
                turn=turn_index,
                segment=segment_index,
                text=''.join(normalized['characters'][to_normalized(start):to_normalized(end)]),
                tts_start=original_starts[start],
                tts_end=original['character_end_times_seconds'][end - 1],
            ))
            start = end
    return result


def spoken_text(text: str) -> str:
    return AUDIO_TAG.sub('', text).strip()


def apply_alignment(segments: List[SegmentTiming], characters: List[dict]) -> None:
    """Set the aligned times of each segment from the forced alignment's characters.

    Segments run from the start of their first spoken character to the end of their last one,
    so the pauses that get attributed to punctuation are left out.
    """
    # Whitespace is ignored since it's only a separator and may not come back as it was sent
    aligned = [c for c in characters if c['text'].strip()]
    expected = [c for s in segments for c in spoken_text(s.text) if c.strip()]
    if [c['text'] for c in aligned] != expected:
        raise ValueError(
            'The forced alignment characters do not match the text of the dialog:\n'
            f'  sent:     {"".join(expected)}\n'
            f'  received: {"".join(c["text"] for c in aligned)}'
        )

    position = 0
    for segment in segments:
        length = sum(1 for c in spoken_text(segment.text) if c.strip())
        segment.characters = aligned[position:position + length]
        voiced = [c for c in segment.characters if c['text'].isalnum()]
        if voiced:
            segment.aligned_start = voiced[0]['start']
            segment.aligned_end = voiced[-1]['end']
        position += length


def request_alignment(audio_file, segments: List[SegmentTiming]) -> dict:
    """Align the whole audio file, which must contain exactly these segments."""
    load_dotenv()
    client = ElevenLabs(api_key=os.environ['ELEVENLABS_API_KEY'])
    with open(audio_file, 'rb') as f:
        return client.forced_alignment.create(
            file=f,
            text=' '.join(filter(None, (spoken_text(s.text) for s in segments))),
        ).model_dump(mode='json')


def clip_ranges(segments: List[SegmentTiming], duration: float, padding: float) -> List[Tuple[float, float]]:
    """Widen each aligned segment by the padding, going at most halfway to its neighbors."""
    result = []
    for i, s in enumerate(segments):
        earliest = (segments[i - 1].aligned_end + s.aligned_start) / 2 if i > 0 else 0.0
        latest = (s.aligned_end + segments[i + 1].aligned_start) / 2 if i + 1 < len(segments) else duration
        result.append((max(s.aligned_start - padding, earliest), min(s.aligned_end + padding, latest)))
    return result


def print_comparison(segments: List[SegmentTiming]) -> None:
    print(f'{"segment":<8} {"tts (s)":>15} {"aligned (s)":>15} {"start diff":>11} {"end diff":>9}  text')
    for s in segments:
        name = f'{s.turn:03d}_{s.segment:03d}'
        tts = f'{s.tts_start:.2f}-{s.tts_end:.2f}'
        if s.aligned_start is None:
            print(f'{name:<8} {tts:>15} {"no speech":>15} {"":>11} {"":>9}  {s.text}')
            continue
        aligned = f'{s.aligned_start:.2f}-{s.aligned_end:.2f}'
        print(f'{name:<8} {tts:>15} {aligned:>15} {s.aligned_start - s.tts_start:>+11.2f} '
              f'{s.aligned_end - s.tts_end:>+9.2f}  {s.text}')


def force_align_dialog(dialog_file, timing_file=None, audio_file=None, output=None,
                       turn_id: Optional[int] = None, reuse: bool = False,
                       padding_ms: int = PADDING_MS) -> List[SegmentTiming]:
    """Split a dialog's audio using forced alignment and compare with the original timings.

    This is for troubleshooting; the dialog file and its existing segment audio are left alone.

    :param dialog_file: Path to the dialog JSON file.
    :param timing_file: Timing file (default: dialog_timing.json next to the dialog).
    :param audio_file: Audio that the timing file describes (default: dialog.mp3 next to the dialog).
    :param output: Output directory (default: forced_alignment next to the dialog).
    :param turn_id: Only process this turn. Required when the timing and audio are for one turn.
    :param reuse: Use the response saved by a previous run instead of calling the API.
    :param padding_ms: Extra audio to keep around each clip. The reported timings don't include this.
    """
    dialog_dir = Path(dialog_file).parent
    timing_file = Path(timing_file or dialog_dir / 'dialog_timing.json')
    audio_file = Path(audio_file or dialog_dir / 'dialog.mp3')
    output_dir = Path(output or dialog_dir / 'forced_alignment')

    exercise = Exercise.model_validate_json(Path(dialog_file).read_text(encoding='utf-8'))
    timings = json.loads(timing_file.read_text(encoding='utf-8'))
    if turn_id is not None and not 0 <= turn_id < len(exercise.dialog):
        raise ValueError(f'The dialog has no turn {turn_id}')

    # The whole audio gets aligned, so it needs the text of everything that's said in it
    whole_dialog = 'voice_segments' in timings
    segments = get_segments(exercise, timings, None if whole_dialog else turn_id)

    response_path = output_dir / 'alignment.json'
    if reuse:
        response = json.loads(response_path.read_text(encoding='utf-8'))
    else:
        response = request_alignment(audio_file, segments)
        output_dir.mkdir(parents=True, exist_ok=True)
        response_path.write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding='utf-8')

    apply_alignment(segments, response['characters'])

    audio = AudioSegment.from_file(audio_file)
    spoken = [s for s in segments if s.aligned_start is not None]
    for s, (start, end) in zip(spoken, clip_ranges(spoken, len(audio) / 1000, padding_ms / 1000)):
        if turn_id is None or s.turn == turn_id:
            clip = audio[round(start * 1000):round(end * 1000)]
            clip.export(output_dir / f'{s.turn:03d}_{s.segment:03d}.mp3', format='mp3')

    if turn_id is not None:
        segments = [s for s in segments if s.turn == turn_id]
    (output_dir / 'comparison.json').write_text(
        json.dumps(
            [{k: v for k, v in asdict(s).items() if k != 'characters'} for s in segments],
            ensure_ascii=False, indent=2,
        ),
        encoding='utf-8',
    )
    print_comparison(segments)
    print(output_dir)
    return segments
