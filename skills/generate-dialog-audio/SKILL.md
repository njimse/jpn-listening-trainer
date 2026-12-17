---
name: generate-dialog-audio
description: Generate Japanese dialog, narration, and combined listening-practice audio using the local jpn-lt CLI. Use when preparing a dialog JSON spec and running `uv run jpn-lt dialog_audio`.
---

# Generate Dialog Audio

Run the command from the repository root. Ensure the project environment is synced first with `uv sync`, and set `ELEVENLABS_API_KEY` in the repository's `.env` file. The key needs the Forced Alignment permission, which is used to split the dialog into segments; if a forced alignment warning is printed, tell the user that the segment audio may be cut imprecisely.

```bash
uv run jpn-lt dialog_audio --dialog test_dialog1.json --library path/to/library
```

## Output

The script creates a dated directory under the library, then a numbered subdirectory for this run, for example `audio-library/2026-11-15/001/`. It writes `dialog.json`, `dialog.mp3`, `context.mp3`, and `full.mp3` there. `full.mp3` combines the context and dialog into a single file. Additionally, `quiz.html` is a comprehension quiz for the dialog, and `transcribe.html` is a transcription exercise for the dialog

The command prints the path to the created numbered directory after generation. Use that printed path to locate all created files.
