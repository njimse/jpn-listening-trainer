import pytest

from jpn_listening_trainer.mora_timing import time_morae


def chars(*timed):
    """Characters from (text, duration) pairs, spoken back to back."""
    result, now = [], 0.0
    for text, duration in timed:
        result.append({'text': text, 'start': now, 'end': now + duration})
        now += duration
    return result


def approx(spans):
    return [pytest.approx(s) for s in spans]


def test_kanji_time_is_divided_over_its_morae():
    timings = time_morae('えきまえで', chars(('駅', 0.4), ('前', 0.4), ('で', 0.3), ('。', 1.0)))
    assert timings == approx([(0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.1)])


def test_small_kana_and_script_differences():
    timings = time_morae('シャツ、だ', chars(('し', 0.1), ('ゃ', 0.1), ('つ', 0.2), ('だ', 0.2)))
    assert timings == approx([(0, 0.2), (0.2, 0.4), (0.4, 0.6)])


def test_ambiguous_division_uses_durations():
    # ひと|に|に or ひとに|に would both be possible for 人に二 without the durations
    timings = time_morae('ひとにに', chars(('人', 0.4), ('に', 0.2), ('二', 0.2)))
    assert timings == approx([(0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8)])
    # はは|は|は|は: the kanji could take 1-2 of the は, depending on where the particle is
    timings = time_morae('はははは', chars(('母', 0.4), ('は', 0.2), ('歯', 0.2)))
    assert timings == approx([(0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8)])


def test_reading_that_does_not_fit():
    assert time_morae('いえ', chars(('は', 0.1), ('い', 0.1))) is None
    assert time_morae('', chars(('は', 0.1))) is None
