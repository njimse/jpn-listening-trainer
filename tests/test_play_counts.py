import pytest

from jpn_listening_trainer.play_counts import count_plays


class Recorder:
    """Builds the log and plays the way that the page does. Each mora takes 1000ms."""

    def __init__(self):
        self.text, self.log, self.plays = '', [], []

    def play(self, start=0, end=10_000, reason='paused'):
        seq = len(self.plays) + 1
        self.plays.append({'seq': seq, 'start_ms': start, 'end_ms': end, 'reason': reason})
        self.log.append({'type': 'play', 'seq': seq, 'text': self.text})
        return self

    def edit(self, pos, inserted, removed='', audio_ms=None):
        assert self.text[pos:pos + len(removed)] == removed
        self.text = self.text[:pos] + inserted + self.text[pos + len(removed):]
        self.log.append({
            'type': 'edit', 'pos': pos, 'removed': removed, 'inserted': inserted,
            'play': len(self.plays) if audio_ms is not None else None, 'audio_ms': audio_ms,
        })
        return self

    def count(self, reading, field='plays', timings=True, **kwargs):
        self.log.append({'type': 'lock', 'text': self.text})
        spans = [(i * 1000, (i + 1) * 1000) for i in range(len(reading))] if timings else None
        morae = count_plays(reading, self.text, self.log, self.plays, spans, **kwargs)['morae']
        return [(m['kana'], m[field]) for m in morae]


def test_filled_gap_with_repeated_kana():
    r = Recorder().play().edit(0, 'たた').play().play().edit(1, 'た')
    assert r.count('たたた') == [('た', 1), ('た', 3), ('た', 1)]


def test_only_plays_covering_the_kana_count():
    r = Recorder().play().edit(0, 'あう').play(1000, 2000).play(1000, 2000).edit(1, 'い')
    # The replays of い came after あ and う were known, and don't include え
    r.play(3000, 4000).edit(3, 'え')
    assert r.count('あいうえ') == [('あ', 1), ('い', 3), ('う', 1), ('え', 2)]


def test_segment_plays():
    r = Recorder().play(0, 1000).edit(0, 'あ').play(500, 2000).edit(1, 'い')
    assert r.count('あい', 'segment_plays') == [('あ', 1), ('い', 2)]


def test_play_in_progress_counts_up_to_its_position():
    r = Recorder().play().play().edit(0, 'あ', audio_ms=1200).edit(1, 'う', audio_ms=1300)
    # う is only reached at 1500ms, so it must have been heard in the first play
    assert r.count('あう') == [('あ', 2), ('う', 1)]
    r = Recorder().play().play().edit(0, 'あい', audio_ms=1000)
    assert r.count('あい') == [('あ', 2), ('い', 1)]


def test_guess_corrected_later_and_back_again():
    r = Recorder().play().edit(0, 'かき').play().edit(0, 'が', 'か').play().edit(0, 'か', 'が')
    assert r.count('かき') == [('か', 3), ('き', 1)]


def test_incorrect_kana_have_all_plays_and_are_flagged():
    r = Recorder().play().edit(0, 'あきう').play().play(2000, 3000)
    # い was typed as き and え is missing
    counts = r.count('あいうえ')
    assert counts == [('あ', 1), ('き', 2), ('う', 1), (None, 2)]
    morae = count_plays('あいうえ', r.text, r.log, r.plays)['morae']
    assert [(m['op'], m['correct'], m['reference_kana']) for m in morae] == [
        ('equal', True, 'あ'), ('substitute', False, 'い'), ('equal', True, 'う'), ('delete', False, 'え'),
    ]


def test_extra_kana_uses_the_point_between_its_neighbors():
    r = Recorder().play().edit(0, 'あんい').play(500, 1500).play(1600, 2000)
    assert r.count('あい') == [('あ', 1), ('ん', 2), ('い', 1)]


def test_spaces_and_romaji_in_progress():
    r = Recorder().play().edit(0, 'k').edit(1, 'y').play().edit(0, 'きょ', 'ky').edit(2, ' う')
    assert r.count('きょう', 'segment_plays', timings=False) == [('きょ', 2), ('う', 2)]


def test_speed_change_is_one_play():
    r = Recorder().play(0, 500, 'rate_change').play(500, 2000).edit(0, 'あ')
    assert r.count('あ') == [('あ', 1)]


def test_resuming_after_a_pause_is_one_play():
    # Paused at the end of あ and resumed slightly later, which is within the tolerance of its midpoint
    r = Recorder().play(0, 550).edit(0, 'あ').play(600, 2000).edit(1, 'い')
    assert r.count('あい') == [('あ', 1), ('い', 1)]
    r = Recorder().play(0, 550).play(600, 2000).edit(0, 'あい')
    assert r.count('あい', 'segment_plays') == [('あ', 1), ('い', 1)]
    assert count_plays('あい', r.text, r.log, r.plays, [(0, 1000), (1000, 2000)])['morae'][0]['plays'] == 1


@pytest.mark.parametrize('start, reason', [
    (500, 'paused'),  # went back a little
    (800, 'paused'),  # skipped ahead
    (600, 'seek'),
])
def test_other_restarts_are_separate_plays(start, reason):
    r = Recorder().play(0, 550, reason).play(start, 2000).edit(0, 'あ')
    assert r.count('あ', 'segment_plays') == [('あ', 2)]


@pytest.mark.parametrize('start, resumes, expected', [
    (900, 1, 1),  # not seeking makes it one play whatever the gap
    (550, None, 2),  # seeking makes it two even without a gap
])
def test_logged_resumes_take_precedence_over_positions(start, resumes, expected):
    r = Recorder().play(0, 550).play(start, 2000).edit(0, 'あ')
    r.plays[0]['resumes'], r.plays[1]['resumes'] = None, resumes
    assert r.count('あ', 'segment_plays') == [('あ', expected)]


def test_typing_while_paused_only_counts_what_was_heard():
    r = Recorder().play(0, 1000).edit(0, 'あい').play(1000, 2000)
    r.plays[0]['resumes'], r.plays[1]['resumes'] = None, 1
    assert r.count('あい') == [('あ', 1), ('い', 0)]


def test_tolerance():
    r = Recorder().play(600, 2000).edit(0, 'あ')
    assert r.count('あ') == [('あ', 1)]
    assert Recorder().play(600, 2000).edit(0, 'あ').count('あ', tolerance_ms=50) == [('あ', 0)]


def test_empty_plays_are_ignored():
    r = Recorder().play().edit(0, 'あ')
    r.log.insert(0, {'type': 'play', 'seq': 99, 'text': ''})
    assert r.count('あ', 'segment_plays') == [('あ', 1)]


def test_without_timings():
    r = Recorder().play().edit(0, 'あ')
    assert r.count('あ', timings=False) == [('あ', None)]


def test_nothing_typed():
    assert Recorder().play().count('あ') == [(None, 1)]


def test_inconsistent_logs_are_rejected():
    r = Recorder().play().edit(0, 'あ')
    with pytest.raises(ValueError):
        count_plays('あ', 'い', r.log, r.plays)
    with pytest.raises(ValueError):
        count_plays('あ', 'あ', r.log, r.plays, [(0, 1), (1, 2)])
    r.log.append({'type': 'play', 'seq': 2, 'text': 'い'})
    with pytest.raises(ValueError):
        count_plays('あ', 'あ', r.log, r.plays)
