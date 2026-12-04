import re
from typing import List, Tuple, Set, Union
from sudachipy import Dictionary, SplitMode
import jamorasep
from rapidfuzz.distance import Levenshtein
from jamdict import Jamdict
import itertools
from argparse import ArgumentParser

TOKENIZER = Dictionary(dict='full').tokenizer()
jam = Jamdict()
# ascii_regex = re.compile('[^a-zA-Z0-9ァ-ヾ]')
# kana_regex = re.compile('[^ァ-ヾ]', flags=re.U)

# CJK Unified Ideographs (common + uncommon Chinese/Japanese kanji)
chinese_japanese_pattern = re.compile(r'[\u4E00-\u9FFF]')

_KATA_TO_HIRA = str.maketrans(
    {chr(c): chr(c - 0x60) for c in range(ord("ァ"), ord("ヶ") + 1)}
    | {"ヽ": "ゝ", "ヾ": "ゞ"}  # iteration marks, same offset
)
_HIRA_TO_KATA = str.maketrans({chr(c): chr(c + 0x60) for c in range(0x3041, 0x3097)})

"ショウ".translate(_KATA_TO_HIRA)  # 'しょう'

def get_kana(input: str, /) -> str:
    # Sudachi "reads" spaces and most symbols as キゴウ; keep their surface form instead so
    # _alignfilter can drop them rather than counting them as morae.
    return ''.join(
        m.surface() if m.part_of_speech()[0] in ('補助記号', '空白') else m.reading_form()
        for m in TOKENIZER.tokenize(input)
    )

def get_mora(input: str, /) -> List[str]:
    return jamorasep.parse(input)

def _alignfilter(input: List[str]) -> List[str]:
    result = [t for t in input if re.fullmatch('^[a-zA-Z0-9ぁ-ゖゝゞァ-ヾ]+$', t, flags=re.U) and t not in ['・']]
    return result


def has_kanji(text):
    return chinese_japanese_pattern.search(text)

def select_best_readings(char_detail, suffix) -> Set[str]:
    results = set()
    onyomi = set()
    kunyomi = set()
    for rm_group in char_detail.rm_groups:
        onyomi.update(r.value for r in rm_group.on_readings)
        kunyomi.update(r.value for r in rm_group.kun_readings)

    for kr in kunyomi:
        if '.' in kr:
            kr_reading, kr_suffix = kr.split('.')
        else:
            kr_reading = kr
            kr_suffix = ''
        if kr_suffix == suffix:
            results.add(kr_reading)

    if results:
        return results

    # if we didn't match any of the readings based on the suffix, just add all of them
    results.update(o.translate(_KATA_TO_HIRA) for o in onyomi)
    results.update(k.split('.')[0] for k in kunyomi)
    return results


def get_char_readings(s) -> Tuple[List[str],List[Set[str]]]:
    char_list = jam.lookup(s).chars
    s_list = list(s)
    lit_to_detail = dict((d.literal, d) for d in char_list)

    readings = []
    segments = []
    kana_suffix = []
    for i in reversed(range(len(s))):
        if s[i] in lit_to_detail:
            # we've got a kanji character
            kana_suffix_str = ''.join(reversed(kana_suffix))
            segments.append(kana_suffix_str)
            readings.append(set([kana_suffix_str]))
            char_readings = select_best_readings(lit_to_detail[s_list[i]], kana_suffix_str)
            segments.append(s[i])
            readings.append(char_readings)
            kana_suffix = [] # reset the kana suffix
        else:
            kana_suffix.append(s_list[i])

    readings = reversed(readings)
    segments = reversed(segments)

    return segments, readings

def get_readings(s, /) -> Set[str]:
    
    results = set()
    if not has_kanji(s):
        # If the string doesn't have any kanji, there's nothing to get the readings of
        results.add(s)
        return results

    lookup = jam.lookup(s)
    if lookup.entries:
        # If we get a hit with the names or entries, use those and skip the chars
        for finding in lookup.entries:
            results.update(kf.text for kf in finding.kana_forms)
        return results

    prefix_lookup = jam.lookup(f'{s}%')
    for finding in prefix_lookup.entries:
        trimmings = set()
        for kanji_form in finding.kanji_forms:
            if kanji_form.text.startswith(s):
                trimmings.add(kanji_form.text[len(s):])
        for kana_form in finding.kana_forms:
            for trim in trimmings:
                if kana_form.text.endswith(trim):
                    results.add(kana_form.text[:-len(trim)])
    return results
    

def _fold_kana(seq: Union[str, List[str]]) -> Union[str, List[str]]:
    """Fold katakana to hiragana so the two scripts compare as equal."""
    if isinstance(seq, str):
        return seq.translate(_KATA_TO_HIRA)
    return [s.translate(_KATA_TO_HIRA) for s in seq]


def align(A: Union[str, List[str]], B: Union[str, List[str]], /) -> Tuple[List[Tuple[str, str]], float]:
    """Align B against reference A, treating katakana and hiragana as the same sound.

    A and B are strings or lists of morae. The edit script is computed on script-folded
    copies, so equivalence also steers which alignment is chosen; the returned blocks are
    slices of the originals. Equal blocks repeat A's slice on both sides, so callers can
    detect them with ``a == b`` whatever script B used.
    """
    codes = Levenshtein.opcodes(_fold_kana(A), _fold_kana(B))
    scores = {'insert': 0, 'delete': 0, 'replace': 0, 'equal': 0}
    result = []
    for c in codes:
        a_side = A[c.src_start:c.src_end]
        b_side = B[c.dest_start:c.dest_end]
        result.append((a_side, a_side if c.tag == 'equal' else b_side))
        scores[c.tag] += max(len(a_side), len(b_side))

    errors = scores['insert'] + scores['delete'] + scores['replace']
    mora_error_rate = errors / float(len(A)) if A else float(bool(errors))

    return result, mora_error_rate

if __name__ == "__main__":

    t_list = [
        'ミオ、最近忙しそうだね。',
        "七時四十分",
        "うん、先月から料理教室に通い始めたの。",
        "今はイタリア料理。"
    ]

    from jamdict import Jamdict
    jam = Jamdict()
    for test_case in t_list:
        print('======')
        print(f"{test_case}")
        variations = []
        segments = []
        orig_segments = TOKENIZER.tokenize(test_case, mode=SplitMode.C)
        print(' | '.join(m.surface() for m in orig_segments))

        num_cat_segments = [m.surface() for m in orig_segments]
        for i in reversed(range(len(orig_segments))):
            try:
                next_lookup = jam.lookup(orig_segments[i+1].surface(), pos=['counter'])
            except IndexError:
                continue
            else:
                if '数詞' in orig_segments[i].part_of_speech() and next_lookup:
                    num_cat_segments[i] = ''.join(num_cat_segments[i:i+2])
                    num_cat_segments.pop(i+1)
        print(' | '.join(num_cat_segments))

        for seg in num_cat_segments:
            s_readings = get_readings(seg)
            if s_readings:
                segments.append(seg)
                variations.append(s_readings)
            else:
                new_segments, readings = get_char_readings(seg)
                segments.extend(new_segments)
                variations.extend(readings)

        print('----')

        for seg, var_set in zip(segments, variations):
            print(f'{seg}')
            for r in var_set:
                print(f'      {r}')
