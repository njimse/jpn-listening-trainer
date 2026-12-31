import json

import pytest
from elevenlabs.core.api_error import ApiError
from pydub import AudioSegment

from jpn_listening_trainer import dialog_audio
from jpn_listening_trainer.forced_alignment import SegmentTiming, apply_alignment, clip_ranges, get_segments
from jpn_listening_trainer.models import Exercise


def make_exercise(*turns):
    return Exercise.model_validate({
        'voices': {'A': {'voice_id': 'a'}},
        'dialog': [{'speaker': 'A', 'segments': t, 'readings': []} for t in turns],
        'narration': {'voice_id': 'n', 'context': ''},
        'qna': [],
    })


def make_alignment(chars, times=None):
    times = times or list(range(len(chars) + 1))
    return {
        'characters': list(chars),
        'character_start_times_seconds': times[:-1],
        'character_end_times_seconds': times[1:],
    }


def aligned_chars(text):
    return [{'text': c, 'start': i / 10, 'end': (i + 1) / 10} for i, c in enumerate(text)]


def test_segments_across_turns():
    text = 'はい。そう？[sad]いえ。'
    timings = {
        'alignment': make_alignment(text),
        'normalized_alignment': make_alignment(text),
        'voice_segments': [{'character_start_index': 0}, {'character_start_index': 6}],
    }
    segments = get_segments(make_exercise(['はい。', 'そう？'], ['[sad]いえ。']), timings)
    assert [(s.turn, s.segment, s.text) for s in segments] == [
        (0, 0, 'はい。'), (0, 1, 'そう？'), (1, 0, '[sad]いえ。'),
    ]
    assert (segments[1].tts_start, segments[1].tts_end) == (3, 6)

    # tags aren't sent, whitespace is ignored, and clips exclude the punctuation
    apply_alignment(segments, aligned_chars('はい。 そう？ いえ。'))
    assert [(s.aligned_start, s.aligned_end) for s in segments] == [(0, 0.2), (0.4, 0.6), (0.8, 1.0)]


def test_normalized_text_of_different_length():
    timings = {
        'alignment': make_alignment('3時。はい。', [0, 2, 3, 4, 5, 6, 7]),
        'normalized_alignment': make_alignment('さんじ。はい。', [0, 1, 2, 3, 4, 5, 6, 7]),
    }
    segments = get_segments(make_exercise(['3時。', 'はい。']), timings)
    assert [s.text for s in segments] == ['さんじ。', 'はい。']


def test_tag_only_segment_has_no_alignment():
    timings = {'alignment': make_alignment('[sigh]はい')}
    segments = get_segments(make_exercise(['[sigh]', 'はい']), timings)
    apply_alignment(segments, aligned_chars('はい'))
    assert segments[0].aligned_start is None
    assert segments[1].aligned_end == 0.2


def test_mismatches_are_rejected():
    timings = {'alignment': make_alignment('はい。')}
    with pytest.raises(ValueError):
        get_segments(make_exercise(['いえ。']), timings)
    segments = get_segments(make_exercise(['はい。']), timings)
    with pytest.raises(ValueError):
        apply_alignment(segments, aligned_chars('はい'))


def test_single_turn_timing_needs_turn_id():
    exercise = make_exercise(['はい'], ['いえ'])
    timings = {'alignment': make_alignment('いえ')}
    with pytest.raises(ValueError):
        get_segments(exercise, timings)
    assert get_segments(exercise, timings, turn_id=1)[0].text == 'いえ'


def test_clip_padding_stops_halfway_to_neighbors():
    segments = [
        SegmentTiming(0, i, '', 0, 0, aligned_start=start, aligned_end=end)
        for i, (start, end) in enumerate([(0.1, 1.0), (1.2, 2.0), (3.0, 3.9)])
    ]
    ranges = clip_ranges(segments, duration=4.0, padding=0.25)
    assert ranges == [pytest.approx(r) for r in [(0, 1.1), (1.1, 2.25), (2.75, 4.0)]]


@pytest.fixture
def dialog_files(tmp_path):
    text = '[sigh]はい。いえ。'
    dialog = tmp_path / 'dialog.json'
    dialog.write_text(make_exercise(['[sigh]'], ['はい。', 'いえ。']).model_dump_json(), encoding='utf-8')
    timing = tmp_path / 'timing.json'
    timing.write_text(json.dumps({
        'alignment': make_alignment(text, [i / 10 for i in range(len(text) + 1)]),
        'voice_segments': [{'character_start_index': 0}, {'character_start_index': 6}],
    }), encoding='utf-8')
    audio = tmp_path / 'audio.wav'
    AudioSegment.silent(3000).export(audio, format='wav')
    return dialog, timing, audio, tmp_path / 'segments'


def split_result(dialog_files):
    dialog, _, _, output = dialog_files
    turns = Exercise.model_validate_json(dialog.read_text(encoding='utf-8')).dialog
    lengths = [len(AudioSegment.from_file(output.parent / p)) for t in turns for p in t.audio_segments]
    return [t.normalized_segments for t in turns], lengths


def test_split_uses_forced_alignment(dialog_files, monkeypatch):
    characters = [
        {'text': c, 'start': start, 'end': start + 0.2}
        for c, start in zip('はい。いえ。', [1.0, 1.2, 1.4, 2.0, 2.2, 2.4])
    ]
    monkeypatch.setattr(dialog_audio, 'request_alignment', lambda *_: {'characters': characters})
    dialog_audio.split_dialog_audio(*dialog_files)
    text, lengths = split_result(dialog_files)
    assert text == [['[sigh]'], ['はい。', 'いえ。']]
    # the tag has no alignment so it keeps its original timing; the others get 150ms of padding
    assert lengths == [pytest.approx(x, abs=60) for x in (600, 700, 700)]


def test_split_falls_back_to_generation_timings(dialog_files, monkeypatch, capsys):
    def fail(*_):
        raise ApiError(status_code=401)
    monkeypatch.setattr(dialog_audio, 'request_alignment', fail)
    dialog_audio.split_dialog_audio(*dialog_files)
    text, lengths = split_result(dialog_files)
    assert text == [['[sigh]'], ['はい。', 'いえ。']]
    assert lengths == [pytest.approx(x, abs=60) for x in (600, 300, 300)]
    assert 'WARNING' in capsys.readouterr().err


def test_split_saves_mora_timings_relative_to_the_clip(dialog_files, monkeypatch, capsys):
    dialog = dialog_files[0]
    exercise = Exercise.model_validate_json(dialog.read_text(encoding='utf-8'))
    exercise.dialog[0].readings = ['']
    exercise.dialog[1].readings = ['はい', 'うん']  # the second one is wrong
    dialog.write_text(exercise.model_dump_json(), encoding='utf-8')
    characters = [
        {'text': c, 'start': start, 'end': start + 0.2}
        for c, start in zip('はい。いえ。', [1.0, 1.2, 1.4, 2.0, 2.2, 2.4])
    ]
    monkeypatch.setattr(dialog_audio, 'request_alignment', lambda *_: {'characters': characters})
    dialog_audio.split_dialog_audio(*dialog_files)
    turns = Exercise.model_validate_json(dialog.read_text(encoding='utf-8')).dialog
    assert turns[0].mora_timings == [None]
    assert turns[1].mora_timings == [[(150, 350), (350, 550)], None]
    assert 'does not match its text' in capsys.readouterr().err
