---
name: generate-dialog
description: Generate a Japanese dialog, narration, and combined listening-practice audio using the local jpn-lt CLI. Use when preparing a dialog JSON spec and running `uv run jpn-lt dialog_audio`.
---

# Generate Dialog Audio

Create a JSON file detailing a dialog with sufficient information to create a listening practice exercise. Some of this will be used to generate audio (leveraging ElevenLabs), while additional information will be used for generating an HTML UX for the exercise, following the multiple-choice question format used in the Japanese Language Proficiency Test (JLPT). The JSON file is passed to the `uv run jpn-lt dialog_audio` command, which generates the audio files.

## Dialog schema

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
		"answer": "シャツ",
		"incorrect_answers": ["ズボン", "靴", "帽子"]
	},
	"audio_effects": {
    "environment_id": "ELEVENLABS_ENVIRONMENT_ID",
    "background_noise_id": "ELEVENLABS_BACKGROUND_NOISE_ID"
  }

}
```

### ElevenLabs IDs

The voices, environments, and background noises are all specified by their ElevenLabs IDs. If the ElevenLabs connector is configured, you should be able to use those APIs to
get appropriate IDs. If that connector is not configured, you can find these IDs in the ElevenLabs Studio web interface. The voice ID is found in the URL when you select a voice, for example `https://beta.elevenlabs.io/voice/<VOICE_ID>`. The environment and background noise IDs are found in the URL when you select an environment or background noise, for example `https://beta.elevenlabs.io/environment/<ENVIRONMENT_ID>`.

## Difficulty levels

To the best of your ability, create dialogs that are at the appropriate level for the user requesting the dialog. This should be informed by current and prior
conversations that you have had with the user. They may explicitly request certain grammar points or vocabulary to be included in the dialog; do your best to
include them in a natural way. The user might also indicate how far they have progressed through a well-known textbook, such as "Genki I" or "Genki II", and you should use that information to inform the dialog content. If the user has not provided any information about their level, you should assume they are at a beginner level.

As shorthand, the user may indicate that they are studying for a particular level of the JLPT. This is additional information to help guide the dialog content; use this in combination with the other information you have regarding the user's proficiency level. If you need access to the scripts and questions for the different levels of the JLPT, you may find resources from the 2018 mock test at the following links (the user may need to approve your access to these sites):

- N5
    - (N5 Questions)[https://www.jlpt.jp/samples/sample2018/pdf/N5L.pdf]
		- (N5 Scripts)[https://www.jlpt.jp/samples/sample2018/pdf/N5script.pdf]
- N4
		- (N4 Questions)[https://www.jlpt.jp/samples/sample2018/pdf/N4L.pdf]
		- (N4 Scripts)[https://www.jlpt.jp/samples/sample2018/pdf/N4script.pdf]
- N3
		- (N3 Questions)[https://www.jlpt.jp/samples/sample2018/pdf/N3L.pdf]
		- (N3 Scripts)[https://www.jlpt.jp/samples/sample2018/pdf/N3script.pdf]
- N2
		- (N2 Questions)[https://www.jlpt.jp/samples/sample2018/pdf/N2L.pdf]
		- (N2 Scripts)[https://www.jlpt.jp/samples/sample2018/pdf/N2script.pdf]
- N1
		- (N1 Questions)[https://www.jlpt.jp/samples/sample2018/pdf/N1L.pdf]
		- (N1 Scripts)[https://www.jlpt.jp/samples/sample2018/pdf/N1script.pdf]
