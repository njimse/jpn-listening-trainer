"""Measure how loud ElevenLabs voices are, so a dialog can use voices with similar volumes."""

import json
import os
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path

import httpx
from dotenv import load_dotenv
from elevenlabs.client import ElevenLabs
from elevenlabs.core.api_error import ApiError
from pydub import AudioSegment

from jpn_listening_trainer.dialog_audio import strip_silence

SAMPLE_TEXT = "こんにちは。今日はいい天気ですね。駅の近くの喫茶店で、一緒にコーヒーを飲みませんか。"
# The same model as dialog generation, so the measurements match what a dialog will sound like
MODEL_ID = "eleven_v4_turbo"
MAX_AGE = timedelta(days=7)
DEFAULT_CACHE = Path(".cache", "voice_volumes.json")


def load_cache(path: Path) -> dict:
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    return cache if isinstance(cache, dict) else {}


def save_cache(path: Path, cache: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(path.name + ".tmp")
    temp_path.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    temp_path.replace(path)


def is_fresh(entry, now: datetime) -> bool:
    """Whether a cached measurement is recent and was made the way we'd make it now."""
    try:
        age = now - datetime.fromisoformat(entry["measured_at"])
        return (
            age < MAX_AGE
            and entry["text"] == SAMPLE_TEXT
            and entry["model_id"] == MODEL_ID
            and {"max_dbfs", "average_dbfs"} <= entry.keys()
        )
    except (KeyError, TypeError, ValueError):
        return False


def measure_volume(audio: AudioSegment) -> dict:
    """Peak and average (RMS) volume in dBFS, ignoring leading and trailing silence."""
    speech = strip_silence(audio)
    if len(speech) == 0:
        raise ValueError("the generated audio is silent")
    return {
        "max_dbfs": round(speech.max_dBFS, 2),
        "average_dbfs": round(speech.dBFS, 2),
    }


def generate_sample(client: ElevenLabs, voice_id: str) -> AudioSegment:
    response = client.text_to_speech.convert(
        voice_id=voice_id,
        text=SAMPLE_TEXT,
        model_id=MODEL_ID,
        language_code="ja",
    )
    return AudioSegment.from_file(BytesIO(b"".join(response)), format="mp3")


def check_voice_volumes(voice_ids, cache_path=DEFAULT_CACHE, refresh: bool = False) -> dict:
    """Return the volume of each voice, only generating audio for those not in the cache.

    A voice that can't be measured gets an ``error`` entry, so one bad ID doesn't
    lose the results of the others.
    """
    cache_path = Path(cache_path)
    cache = load_cache(cache_path)
    now = datetime.now(timezone.utc)
    client = None
    results = {}
    for voice_id in dict.fromkeys(voice_ids):
        entry = cache.get(voice_id)
        if not refresh and is_fresh(entry, now):
            results[voice_id] = {**entry, "cached": True}
            continue

        if client is None:
            load_dotenv()
            client = ElevenLabs(api_key=os.getenv("ELEVENLABS_API_KEY"))
        try:
            volume = measure_volume(generate_sample(client, voice_id))
        except ApiError as e:
            results[voice_id] = {"error": f"ElevenLabs API error {e.status_code}: {e.body}"}
            continue
        except (httpx.HTTPError, ValueError) as e:
            results[voice_id] = {"error": str(e)}
            continue

        entry = {
            **volume,
            "measured_at": now.isoformat(timespec="seconds"),
            "model_id": MODEL_ID,
            "text": SAMPLE_TEXT,
        }
        cache[voice_id] = entry
        # Save as we go so that audio which has been paid for isn't regenerated after a failure
        save_cache(cache_path, cache)
        results[voice_id] = {**entry, "cached": False}
    return results
