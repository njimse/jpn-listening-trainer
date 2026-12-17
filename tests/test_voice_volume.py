import json
from datetime import datetime, timedelta, timezone

import pytest
from elevenlabs.core.api_error import ApiError
from pydub import AudioSegment
from pydub.generators import Sine

from jpn_listening_trainer import voice_volume
from jpn_listening_trainer.voice_volume import check_voice_volumes, measure_volume


def tone(gain=-6.0):
    return Sine(440).to_audio_segment(duration=500).apply_gain(gain)


@pytest.fixture
def generated(monkeypatch):
    """Replace audio generation, recording which voices were generated."""
    calls = []

    def fake_generate(client, voice_id):
        if voice_id == 'bad':
            raise ApiError(status_code=404, body='voice not found')
        calls.append(voice_id)
        return tone()

    monkeypatch.setattr(voice_volume, 'ElevenLabs', lambda **kwargs: None)
    monkeypatch.setattr(voice_volume, 'generate_sample', fake_generate)
    return calls


def test_measure_volume_ignores_surrounding_silence():
    silence = AudioSegment.silent(duration=2000, frame_rate=44100)
    padded = measure_volume(silence + tone() + silence)
    assert padded == pytest.approx(measure_volume(tone()), abs=0.1)
    assert padded['max_dbfs'] == pytest.approx(-6.0, abs=0.1)
    assert padded['average_dbfs'] == pytest.approx(-9.0, abs=0.1)


def test_second_check_uses_cache(tmp_path, generated):
    cache = tmp_path / 'cache' / 'volumes.json'
    first = check_voice_volumes(['a'], cache)
    second = check_voice_volumes(['a'], cache)
    assert generated == ['a']
    assert first['a']['cached'] is False
    assert second['a'] == {**first['a'], 'cached': True}
    assert json.loads(cache.read_text(encoding='utf-8'))['a']['max_dbfs'] == first['a']['max_dbfs']


def test_old_entries_and_refresh_are_measured_again(tmp_path, generated):
    cache = tmp_path / 'volumes.json'
    check_voice_volumes(['a', 'b'], cache)
    data = json.loads(cache.read_text(encoding='utf-8'))
    data['a']['measured_at'] = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
    cache.write_text(json.dumps(data), encoding='utf-8')

    check_voice_volumes(['a', 'b'], cache)
    assert generated == ['a', 'b', 'a']
    check_voice_volumes(['b'], cache, refresh=True)
    assert generated == ['a', 'b', 'a', 'b']


def test_failed_voice_does_not_lose_others(tmp_path, generated):
    cache = tmp_path / 'volumes.json'
    results = check_voice_volumes(['a', 'bad', 'b'], cache)
    assert '404' in results['bad']['error']
    assert set(json.loads(cache.read_text(encoding='utf-8'))) == {'a', 'b'}


def test_corrupt_cache_is_replaced(tmp_path, generated):
    cache = tmp_path / 'volumes.json'
    cache.write_text('{not json', encoding='utf-8')
    check_voice_volumes(['a'], cache)
    assert generated == ['a']
    assert 'a' in json.loads(cache.read_text(encoding='utf-8'))
