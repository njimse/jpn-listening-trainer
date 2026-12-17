---
name: generate-dialog-audio
description: Generate Japanese dialog, narration, and combined listening-practice audio using the local jpn-lt CLI. Use when preparing a dialog JSON spec and running `uv run jpn-lt dialog_audio`.
---

# Generate Dialog Audio

Run the command from the repository root. Ensure the project environment is synced first with `uv sync`, and set `ELEVENLABS_API_KEY` in the repository's `.env` file. The key needs the Forced Alignment permission, which is used to split the dialog into segments; if a forced alignment warning is printed, tell the user that the segment audio may be cut imprecisely.

```bash
uv run jpn-lt dialog_audio --dialog test_dialog1.json --library path/to/library
```

`--dialog` is required and points to a UTF-8 JSON dialog specification. `--library` is required and is used as the output root directory. You should use a consistent library directory across calls so that subdirectories can be collected

## Input schema

The specification is a JSON object with:

- `voices`: object mapping each speaker name used in `dialog` to an ElevenLabs voice ID.
- `dialog`: ordered array of two-element arrays. Each entry is `[speaker_name, spoken_text]`. The speaker name must exist in `voices`.
- `narration`: object with `voice_id`, `context`, and `question`. The narration voice ID is used to generate the context and question audio. Note that the context and the question are stitched together in the final `full.mp3` output, with a pause between them, so the question should *not* be included in the context text.
- `audio_effects`: optional object passed to the ElevenLabs dialog generation request. This can be used to specify the `environment_id` and `background_noise_id` for the dialog audio.
- Other properties, such as `answer` and `alt_answers`, may be included in the JSON and are preserved in the saved `dialog.json`, but are not used by audio generation.

Example:

```json
{
	"voices": {
		"Haruno": "ELEVENLABS_VOICE_ID_1",
		"Ren": "ELEVENLABS_VOICE_ID_2"
	},
	"dialog": [
		["Haruno", "いらっしゃいませ。何か御用でしょうか。"],
		["Ren", "シャツを買いたいんですが。"]
	],
	"narration": {
		"voice_id": "ELEVENLABS_NARRATION_VOICE_ID",
		"context": "男の人と女の人が話しています。",
		"question": "何を買いたいですか。",
		"answer": "シャツ"
	},
	"audio_effects": {
    "environment_id": "ELEVENLABS_ENVIRONMENT_ID",
    "background_noise_id": "ELEVENLABS_BACKGROUND_NOISE_ID"
  }
}
```

## Output

The script creates a dated directory under the library, then a numbered subdirectory for this run, for example `audio-library/2026-11-15/001/`. It writes `dialog.json`, `dialog.mp3`, `context.mp3`, `question.mp3`, and `full.mp3` there. `full.mp3` combines the context, question, dialog, and a repeated question with pauses.

The command prints the path to the created numbered directory after generation. Use that printed path to locate all created files.
