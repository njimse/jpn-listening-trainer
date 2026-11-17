import json

import os
import re
import base64
from datetime import datetime
from pathlib import Path, PurePath
from typing import List, Tuple
from elevenlabs.client import ElevenLabs
from dotenv import load_dotenv
from pydub import AudioSegment
   
from jpn_listening_trainer.models import Exercise

def match_loudness(
    seg: AudioSegment,
    reference: AudioSegment,
    peak_ceiling_dbfs: float = -1.0,
) -> AudioSegment:
    """Return ``seg`` with its gain set so its speech loudness matches ``reference``.

    Also converts ``seg`` to the reference's frame rate, channel count and sample
    width so the two can be stitched together cleanly. If the gain would push
    peaks above ``peak_ceiling_dbfs`` (only possible when boosting), the gain is
    reduced to avoid clipping.
    """
    seg = (
        seg.set_frame_rate(reference.frame_rate)
        .set_channels(reference.channels)
        .set_sample_width(reference.sample_width)
    )
    gain = reference.max_dBFS - seg.max_dBFS
    if seg.max_dBFS + gain > peak_ceiling_dbfs:
        gain = peak_ceiling_dbfs - seg.max_dBFS
    return seg.apply_gain(gain)

def _prepare_dialog_input(dialog: dict):
    """
    Prepare the input for the ElevenLabs API based on the dialog data.
    """
    result = []
    for speaker, text in dialog["dialog"]:
        result.append({
            "text": text,
            "voice_id": dialog["voices"][speaker]
        })
    return result

def normalize_volume(dialog, context):
    dialog_audio = AudioSegment.from_file(dialog)
    context_audio = AudioSegment.from_file(context)

    # Match the volume of context and question to the dialog
    context_audio = match_loudness(context_audio, dialog_audio)

    # Export the normalized audio files
    context_audio.export(context, format=Path(context).suffix.lstrip("."))

def join_audio(dialog, context, output, silence_seconds=2):
    dialog_audio = AudioSegment.from_file(dialog)
    context_audio = AudioSegment.from_file(context)

    silence = AudioSegment.silent(
        duration=round(silence_seconds * 1000),
        frame_rate=dialog_audio.frame_rate,
    )
    silence = silence.set_channels(dialog_audio.channels).set_sample_width(
        dialog_audio.sample_width
    )

    combined = context_audio + silence + dialog_audio
    output_format = Path(output).suffix.lstrip(".")
    combined.export(output, format=output_format)

def generate_dialog_audio(dialog_file_path: str, library_path: str):
    load_dotenv()
    with open(dialog_file_path, "r", encoding="utf-8") as f:
        exercise = Exercise.model_validate_json(f.read())

    # prepare the output directory
    today_date = datetime.now().strftime("%Y-%m-%d")
    date_dir = Path(library_path, today_date)
    date_dir.mkdir(parents=True, exist_ok=True)

    # list the directory and find the next available file name
    dir_listing = [0] + [int(x.parts[-1]) for x in date_dir.iterdir() if x.is_dir()]
    dialog_index = max(dir_listing) + 1
    output_dir = Path(date_dir, f"{dialog_index:03d}")
    output_dir.mkdir(parents=True, exist_ok=True)

    # Save the dialog JSON to the output directory
    output_dialog = Path(output_dir, "dialog.json")
    output_dialog.write_text(
        exercise.model_dump_json(indent=2),
        encoding="utf-8",
    )
    # Prepare the input for the ElevenLabs API
    # elevenlabs_input = _prepare_dialog_input(dialog)
    elevenlabs_input = exercise.composed_dialog()

    client = ElevenLabs(api_key=os.getenv("ELEVENLABS_API_KEY"))
    dialog_response = client.text_to_dialogue.convert_with_timestamps(
        inputs=elevenlabs_input,
        model_id="eleven_v4_turbo",
        audio_effects=exercise.audio_effects.model_dump() if exercise.audio_effects else None
    )
    dialog_audio_path = Path(output_dir, "dialog.mp3")
    dialog_audio_path.write_bytes(
        base64.b64decode(dialog_response.audio_base_64)
    )

    timing_path = Path(output_dir, "dialog_timing.json")
    timing_path.write_text(
        dialog_response.model_dump_json(exclude={"audio_base_64"}, indent=2),
        encoding="utf-8",
    )

    context_response = client.text_to_speech.convert(
        text=exercise.narration.context,
        voice_id=exercise.narration.voice_id,
        model_id="eleven_v4_turbo",
        voice_settings={"stability": 0.95}
    )
    context_audio_path = Path(output_dir, "context.mp3")
    with open(context_audio_path, "wb") as f:
        f.write(b"".join(context_response))

    # question_response = client.text_to_speech.convert(
    #     text=dialog["narration"]["question"],
    #     voice_id=dialog["narration"]["voice_id"],
    #     model_id="eleven_v4_turbo",
    #     voice_settings={"stability": 0.95}
    # )
    # question_audio_path = Path(output_dir, "question.mp3")
    # with open(question_audio_path, "wb") as f:
    #     f.write(b"".join(question_response))

    normalize_volume(dialog_audio_path, context_audio_path)
    join_audio(dialog_audio_path, context_audio_path, Path(output_dir, "full.mp3"), silence_seconds=1.5)

    print(output_dir)

def split_dialog_audio(dialog_file, dialog_timings_file, dialog_audio_file, output):
    with open(dialog_file, encoding='utf-8') as f:
        exercise = Exercise.model_validate_json(f.read())
    with open(dialog_timings_file, encoding='utf-8') as f:
        timings_json = json.load(f)

    output_dir = Path(output)
    output_dir.mkdir(parents=True, exist_ok=True)

    dialog_audio = AudioSegment.from_file(dialog_audio_file)
    turns = zip(exercise.dialog, timings_json['voice_segments'])
    char_start_times = timings_json['alignment']["character_start_times_seconds"]
    char_end_times = timings_json['alignment']["character_end_times_seconds"]

    for turn, timing in turns:

        start_char_index = timing["character_start_index"]
        for turn_seg_index, turn_text in enumerate(turn.segments):
            
            file_name = f"{timing['dialogue_input_index']:03d}_{turn_seg_index:03d}.mp3"
            end_char_index = start_char_index + len(turn_text) - 1 
            start_ms = char_start_times[start_char_index] * 1000
            try:
                end_ms = char_end_times[end_char_index] * 1000
            except IndexError:
                end_ms = char_end_times[-1] * 1000

            turn_seg_audio = dialog_audio[max(0, start_ms - 50):end_ms - 100]
            turn_seg_audio_path = Path(output_dir, file_name)
            turn_seg_audio.export(turn_seg_audio_path, format='mp3')

            start_char_index = end_char_index + 1
