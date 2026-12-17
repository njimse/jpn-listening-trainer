---
name: check-voice-volume
description: Measure how loud ElevenLabs voices are using the local jpn-lt CLI, so that the voices in a Japanese dialog have similar volumes. Use when choosing or comparing voice IDs for a dialog, before generating its audio, or when the user says a voice is too quiet or too loud.
---

# Check Voice Volume

Some ElevenLabs voices are much quieter than others, which makes a dialog harder to listen to than it needs to be. Check the volume of candidate voices before putting them in a dialog.

Run the command from the repository root. Sync the environment first with `uv sync` if `uv run jpn-lt` fails to import, and set `ELEVENLABS_API_KEY` in the repository's `.env` file.

## Check the voices

Pass every voice ID you are considering, including the narrator:

```bash
uv run jpn-lt voice_volume <VOICE_ID> [<VOICE_ID> ...]
```

Voice IDs can be found with the ElevenLabs connector, if it's configured.

The output is JSON keyed by voice ID:

- `average_dbfs`: average (RMS) volume of the speech. This is the best guide to how loud the voice sounds.
- `max_dbfs`: peak volume.
- `cached`: whether the value came from the cache.
- `error`: present instead of the above if the voice couldn't be measured. The command then exits with status 1, but the other voices' results are still valid.

Both volumes are negative, and closer to 0 is louder.

Each new measurement generates a short sample, which uses ElevenLabs credits. Results are cached for a week in `.cache/voice_volumes.json`, so checking a voice again is free. Only add `--refresh` if the user asks for a new measurement.

## Choose the voices

- Keep the `average_dbfs` of the speakers in a dialog within about 3 dB of each other. If one is further off, pick a different voice and check it.
- A difference in `max_dbfs` alone matters less, since a single sharp sound can set the peak.
- The `distance` setting of a voice in the dialog makes it quieter still, so account for that when a speaker is placed away from the microphone.
