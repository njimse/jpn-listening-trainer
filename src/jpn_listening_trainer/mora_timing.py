"""Work out when each mora of a segment's reading is spoken.

Forced alignment times the characters of the written text. Kana in the text are matched with the
same kana in the reading; whatever is left of the reading belongs to the kanji and digits between
them, and is spread evenly over the time that those take.
"""
import re
from typing import List, Optional, Tuple

# ヵ and ヶ aren't included since they are usually read か or が
_KANA = re.compile(r'[ぁ-ゖァ-ヴー]')
_TAG = re.compile(r'\[[^\[\]]*\]')

Span = Tuple[float, float]


def reading_morae(reading: str) -> List[str]:
    """The morae that a transcription of this reading is scored against."""
    # Imported lazily since this loads the dictionaries
    from jpn_listening_trainer.alignment import _alignfilter, get_mora

    return _alignfilter(get_mora(_TAG.sub('', reading).strip()))


def _text_items(characters: List[dict]) -> List[Tuple[Optional[str], float, float]]:
    """Group timed characters into (mora, start, end), with None as the mora for a run of kanji etc."""
    from jpn_listening_trainer.alignment import _fold_kana, get_mora

    groups = []
    kind = None
    for c in characters:
        new_kind = None if not c['text'].isalnum() else 'kana' if _KANA.fullmatch(c['text']) else 'other'
        if new_kind and new_kind == kind:
            groups[-1][1].append(c)
        elif new_kind:
            groups.append((new_kind, [c]))
        kind = new_kind

    items = []
    for kind, chars in groups:
        if kind == 'other':
            items.append((None, chars[0]['start'], chars[-1]['end']))
            continue
        position = 0
        for mora in get_mora(''.join(c['text'] for c in chars)):
            part = chars[position:position + len(mora)]
            items.append((_fold_kana(mora), part[0]['start'], part[-1]['end']))
            position += len(mora)
    return items


def time_morae(reading: str, characters: List[dict]) -> Optional[List[Span]]:
    """Time each of ``reading_morae(reading)`` from the timed characters of the written text.

    ``characters`` are ``{'text', 'start', 'end'}``. Returns None if the reading doesn't fit the text.
    """
    from jpn_listening_trainer.alignment import _fold_kana

    morae = _fold_kana(reading_morae(reading))
    items = _text_items(characters)
    if not morae or not items:
        return None
    average = sum(end - start for _, start, end in items) / len(morae)

    # best[j]: (cost, morae used by each item) for the items so far covering the first j morae.
    # There can be several ways to divide up the reading (e.g. 母は and ははは), so prefer the one
    # where the length of each kanji run is the most plausible for its number of morae.
    best = {0: (0.0, ())}
    for mora, start, end in items:
        following = {}
        for j, (cost, counts) in best.items():
            if mora is not None:
                options = [(1, 0.0)] if j < len(morae) and morae[j] == mora else []
            else:
                options = [(n, (n * average - (end - start)) ** 2) for n in range(1, len(morae) - j + 1)]
            for n, extra in options:
                if j + n not in following or cost + extra < following[j + n][0]:
                    following[j + n] = (cost + extra, counts + (n,))
        best = following
    if len(morae) not in best:
        return None

    result = []
    for (_, start, end), count in zip(items, best[len(morae)][1]):
        step = (end - start) / count
        result.extend((start + i * step, start + (i + 1) * step) for i in range(count))
    return result
