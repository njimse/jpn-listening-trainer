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
from pydub.silence import detect_leading_silence
   
from jpn_listening_trainer.models import Exercise
from jpn_listening_trainer.quiz import generate_quiz_html
from jpn_listening_trainer.transcribe import generate_transcription_html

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

def strip_silence(sound, silence_threshold=-50.0):
    """Remove leading and trailing silence from an AudioSegment."""
    # Detect leading silence
    start_trim = detect_leading_silence(sound, silence_threshold=silence_threshold)
    # Detect trailing silence by reversing the segment
    end_trim = detect_leading_silence(sound.reverse(), silence_threshold=silence_threshold)
    # Slice out the silence
    trimmed = sound[start_trim : len(sound) - end_trim]
    return trimmed

def join_audio(dialogs, context, output, silence_seconds=2):
    turn_audios = []
    
    for turn in dialogs:
        next_audio = strip_silence(AudioSegment.from_file(turn))
        turn_audios.append(next_audio)

    context_audio = AudioSegment.from_file(context)

    context_silence = AudioSegment.silent(
        duration=round(silence_seconds * 1000),
        frame_rate=turn_audios[0].frame_rate,
    )
    context_silence = context_silence.set_channels(turn_audios[0].channels).set_sample_width(
        turn_audios[0].sample_width
    )
    turn_silence = AudioSegment.silent(
        duration=round(silence_seconds * 25),
        frame_rate=turn_audios[0].frame_rate,
    )
    turn_silence = context_silence.set_channels(turn_audios[0].channels).set_sample_width(
        turn_audios[0].sample_width
    )

    dialog_audio = None
    for turn in turn_audios:
        if dialog_audio is None:
            dialog_audio = turn
        else:
            dialog_audio = dialog_audio + turn_silence + turn

    combined = context_audio + context_silence + dialog_audio
    output_format = Path(output).suffix.lstrip(".")
    combined.export(output, format=output_format)

def generate_dialog_audio(dialog_file_path: str, library_path: str, as_dialog: bool=False):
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
    # elevenlabs_input = exercise.composed_dialog()
    dialog_audio_paths = []
    if as_dialog:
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
        dialog_audio_paths.append(dialog_audio_path)

        timing_path = Path(output_dir, "dialog_timing.json")
        timing_path.write_text(
            dialog_response.model_dump_json(exclude={"audio_base_64"}, indent=2),
            encoding="utf-8",
        )

        split_dialog_audio(output_dialog, timing_path, dialog_audio_path, Path(output_dir, "dialog_segments"))
    else:
        
        join_segs = False
        join_segs = True
        segments_dir = Path(output_dir, "dialog_segments")
        segments_dir.mkdir(parents=True, exist_ok=True)
        elevenlabs_input = exercise.composed_dialog(effects=True, join_segments=join_segs)
        client = ElevenLabs(api_key=os.getenv("ELEVENLABS_API_KEY"))
        prev_request_ids = []
        dialog_audio_paths = []
        for turn_id, turn in enumerate(elevenlabs_input):
            prev_request_ids = []
            effects = exercise.audio_effects.model_dump() if exercise.audio_effects else {}
            effects.update(turn['audio_effects'])

            exercise.dialog[turn_id].normalized_segments = []
            exercise.dialog[turn_id].audio_segments = []

            if join_segs == False:
                for seg_id, segment in enumerate(turn['text']):
                    turn_response = client.text_to_speech.with_raw_response.convert_with_timestamps(
                        voice_id=turn['voice_id'],
                        text=segment,
                        model_id="eleven_v4_turbo",
                        language_code="ja",
                        voice_settings={"speed": exercise.speed} if exercise.speed is not None else None,
                        audio_effects=effects,
                        previous_request_ids=prev_request_ids[-3:] if prev_request_ids else None
                    )
                    prev_request_ids.append(turn_response.headers.get("request-id"))
                    dialog_audio_path = Path(output_dir, "dialog_segments", f"{turn_id:03d}_{seg_id:03d}.mp3")
                    dialog_audio_path.write_bytes(
                        base64.b64decode(turn_response.data.audio_base_64)
                    )
                    
                    exercise.dialog[turn_id].audio_segments.append(dialog_audio_path.relative_to(output_dir).as_posix())
                    dialog_audio_paths.append(dialog_audio_path)
                    
                    timing_path = Path(output_dir, "dialog_segments", f"timing.{turn_id:03d}_{seg_id:03d}.json")
                    timing_path.write_text(
                        turn_response.data.model_dump_json(exclude={"audio_base_64"}, indent=2),
                        encoding="utf-8"
                    )
                    exercise.dialog[turn_id].normalized_segments.append(''.join(turn_response.data.normalized_alignment.characters))
            else:
                turn_response = client.text_to_speech.with_raw_response.convert_with_timestamps(
                    voice_id=turn['voice_id'],
                    text=turn['text'],
                    model_id="eleven_v4_turbo",
                    language_code="ja",
                    voice_settings={"speed": exercise.speed} if exercise.speed is not None else None,
                    audio_effects=effects,
                    previous_request_ids=prev_request_ids[-1] if prev_request_ids else None
                )
                prev_request_ids.append(turn_response.headers.get("request-id"))
                dialog_audio_path = Path(output_dir, f"dialog.{turn_id:03d}.mp3")
                dialog_audio_path.write_bytes(
                    base64.b64decode(turn_response.data.audio_base_64)
                )
                dialog_audio_paths.append(dialog_audio_path)
                timing_path = Path(output_dir, f"dialog_timing.{turn_id:03d}.json")
                timing_path.write_text(
                    turn_response.data.model_dump_json(exclude={"audio_base_64"}, indent=2),
                    encoding="utf-8"
                )
                split_dialog_audio(output_dialog, timing_path, dialog_audio_path, Path(output_dir, "dialog_segments"), turn_id=turn_id)

    if as_dialog == False and join_segs == False:
        with open(output_dialog, 'w', encoding='utf8') as f:
            f.write(exercise.model_dump_json(indent=2))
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

    full_audio_path = Path(output_dir, "full.mp3")
    quiz_file = Path(output_dir, 'quiz.html')
    transcription_file = Path(output_dir, 'transcribe.html')
    normalize_volume(dialog_audio_paths[0], context_audio_path)
    for i in range(len(dialog_audio_paths)):
        if i == 0:
            continue
        normalize_volume(dialog_audio_paths[0], dialog_audio_paths[i])
    join_audio(dialog_audio_paths, context_audio_path, full_audio_path, silence_seconds=1.5)
    
    generate_quiz_html(output_dialog, full_audio_path, quiz_file)
    generate_transcription_html(output_dialog, transcription_file)
    print(output_dir)


def split_dialog_audio(dialog_file, dialog_timings_file, dialog_audio_file, output, turn_id=None):
    with open(dialog_file, encoding='utf-8') as f:
        exercise = Exercise.model_validate_json(f.read())
    with open(dialog_timings_file, encoding='utf-8') as f:
        timings_json = json.load(f)

    output_dir = Path(output)
    output_dir.mkdir(parents=True, exist_ok=True)

    dialog_audio = AudioSegment.from_file(dialog_audio_file)
    # turns = zip(exercise.dialog, timings_json['voice_segments'])
    char_start_times = timings_json['alignment']["character_start_times_seconds"]
    char_end_times = timings_json['alignment']["character_end_times_seconds"]
    client = ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"])
    segment_start = 0
    for turn_counter, turn in enumerate(exercise.dialog):
        if turn_id is not None and turn_counter != turn_id:
            # if we're doing a single turn, then skip over the other turns in the dialog
            continue
        turn.normalized_segments = []
        turn.audio_segments = []
        # turn.asr_segments = []
        if 'voice_segments' in timings_json:
            start_char_index = timings_json["voice_segments"][turn_counter]["character_start_index"]
        else:
            start_char_index = 0
        for turn_seg_index, turn_text in enumerate(turn.segments):
            
            file_name = f"{turn_counter:03d}_{turn_seg_index:03d}.mp3"
            end_char_index = start_char_index + len(turn_text) - 1 
            start_s = char_start_times[start_char_index]
            try:
                end_s = char_end_times[end_char_index]
            except IndexError:
                end_s = char_end_times[-1]
            
            normalized_text, segment_start = get_normalized_text(timings_json["normalized_alignment"], start_s, end_s, hint=segment_start)
            turn.normalized_segments.append(normalized_text)
            # print(f'turn: {turn_text}')
            # print(f'norm: {normalized_text}')
            # print('--------')
            start_ms = start_s * 1000
            end_ms = end_s * 1000

            turn_seg_audio = dialog_audio[start_ms:end_ms]
            turn_seg_audio_path = Path(output_dir, file_name)
            turn_seg_audio.export(turn_seg_audio_path, format='mp3')
            turn.audio_segments.append(turn_seg_audio_path.relative_to(output_dir.parent).as_posix())

            # turn.asr_segments.append(asr_text)
            start_char_index = end_char_index + 1

    # write the new dialog file with the normalized segments provided
    # as well as the paths to the audio segments
    
    Path(dialog_file).write_text(
        exercise.model_dump_json(indent=2),
        encoding="utf-8",
    )

def get_normalized_text(alignment_info, start_s, end_s, hint=0):
    start_index = None
    end_index = None
    for i, start_time in enumerate(alignment_info['character_start_times_seconds'][hint:], start=hint):
        if start_time >= start_s:
             start_index = i
            #  print(f'start: {start_s} -- {start_time}')
             break

    for j, end_time in enumerate(alignment_info['character_end_times_seconds'][i:], start=i):
        if end_time > end_s:
            end_index = j
            # print(f'end: {end_s} -- {end_time}')
            break
    

    if end_index is None:
        text = ''.join(alignment_info['characters'][start_index:])
    else:
        text = ''.join(alignment_info['characters'][start_index:end_index])
    return text, end_index


