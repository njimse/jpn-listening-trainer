from elevenlabs import ElevenLabs
import json
import os
from pathlib import Path

from dotenv import load_dotenv

def get_catalog(output_file):
    load_dotenv()
    client = ElevenLabs(api_key=os.getenv("ELEVENLABS_API_KEY"))
    catalog = client.audio_effects.get_catalog()
    of = Path(output_file)
    of.write_text(catalog.model_dump_json(indent=2), encoding='utf8')
