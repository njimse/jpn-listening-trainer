import pytest

from jpn_listening_trainer.alignment import _alignfilter, align

filter_test_data = [
    (['ヤ', 'メ', 'タ', 'ン', 'ダ', 'ッ', 'テ', '?'],
     ['ヤ', 'メ', 'タ', 'ン', 'ダ', 'ッ', 'テ']),
    ([','], [])
]
@pytest.mark.parametrize("in_text, ref_text", filter_test_data)
def test_filtering(in_text, ref_text):
    result = _alignfilter(in_text)
    assert result == ref_text


align_test_data = [
    # runs of equal morae come back as one block
    ('わたし', 'わたくし', [('わた', 'わた'), ('', 'く'), ('し', 'し')], 1 / 3),
    ('しつ', 'シツ', [('しつ', 'しつ')], 0.0),
    # mixed scripts on both sides
    ('しツ', 'シつ', [('しツ', 'しツ')], 0.0),
    # only the genuinely different mora is an error
    ('しつ', 'シチ', [('し', 'し'), ('つ', 'チ')], 0.5),
    # lists of morae, as the server passes them
    (['シャ', 'ツ'], ['しゃ', 'つ'], [(['シャ', 'ツ'], ['シャ', 'ツ'])], 0.0),
    (['シ', 'チ', 'ジ'], ['な', 'な', 'じ'], [(['シ', 'チ'], ['な', 'な']), (['ジ'], ['ジ'])], 2 / 3),
]
@pytest.mark.parametrize("a_side, b_side, ref_alignment, ref_rate", align_test_data)
def test_align(a_side, b_side, ref_alignment, ref_rate):
    alignment, rate = align(a_side, b_side)
    assert alignment == ref_alignment
    assert rate == pytest.approx(ref_rate)


def test_filter_keeps_hiragana():
    assert _alignfilter(['わ', 'タ', 'ー', '、', 'し']) == ['わ', 'タ', 'ー', 'し']
