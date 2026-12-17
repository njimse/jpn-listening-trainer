---
name: generate-dialog
description: Generate the configuration detailing a Japanese dialog, narration, and questions for use as a listening comprehension and transcription exercise.
---

# Generate Dialog Audio

Create a JSON file detailing a dialog with sufficient information to create a listening practice exercise. Some of this will be used to generate audio (leveraging ElevenLabs), while additional information will be used for generating an HTML UX for the exercise, following the multiple-choice question format used in the Japanese Language Proficiency Test (JLPT). The JSON file is passed to the `uv run jpn-lt dialog_audio` command, which generates the audio files.

## Dialog schema

The specification is a JSON object with:

- `voices`: object mapping each speaker name used in `dialog` to an ElevenLabs voice ID.
- `dialog`: ordered array of maps. Each entry defines a `speaker` (mapping to a voice from the `voices` map), and a `segments` list. The `segments` specifies the text that
    is used to generate audio for that speaker's turn. A separate audio file will be created for each entry in the `segments` list for use in transcription exercises. For this
    reason, each entry should be as semantically coherent as possible, but not too long. Punctuation such as commas and periods should generally be segment final. If the entries
    are still too long, split according to clause boundaries as best you can.
- `narration`: object with `voice_id`, `context`, and `question`. The narration voice ID is used to generate the context and question audio. Note that the context and the question are stitched together in the final `full.mp3` output, with a pause between them, so the question should *not* be included in the context text.
- `audio_effects`: optional object passed to the ElevenLabs dialog generation request. This can be used to specify the `environment_id` and `background_noise_id` for the dialog audio.
- `qna` defines a list of mapping entries. Each entry should define the `question`, the correct `answer` and three `incorrect_answers`. Questions can be categorized as "gist", "detail", and "inference". A "gist" question tests basic comprehension of the dialog, a "detail" question tests if the listener caught key information, and "inference" tests information that can be understood from the dialog but is not stated directly. The "inference" type questions may focus on indirect or changed information, or may even quiz the user on conclusions that can be made based on grammatical aspects (e.g. the relative social standing of the dialog participants). You should create at least one each of the "gist" and "detail" questions even for a short dialog, and generally you should create at least 5 or 6 questions total.

Example:

```json
{
	"voices": {
		"Haruno": "ELEVENLABS_VOICE_ID_1",
		"Ren": "ELEVENLABS_VOICE_ID_2"
	},
	"dialog": [
		{"speaker": "Haruno", 
		 "segments": ["[bright]いらっしゃいませ。", "何か御用でしょうか。"]},
		{"speaker": "Ren",
		 "segments": ["[timidly]シャツを買いたいんですが。"]}
	],
	"narration": {
		"voice_id": "ELEVENLABS_NARRATION_VOICE_ID",
		"context": "男の人と女の人が話しています。",
	},
	"qna":[
			{
			"question": "何を買いたいですか。",
			"answer": "シャツ",
			"incorrect_answers": ["ズボン", "靴", "帽子"]
		}
	],
	"audio_effects": {
    "environment_id": "ELEVENLABS_ENVIRONMENT_ID",
    "background_noise_id": "ELEVENLABS_BACKGROUND_NOISE_ID"
  }
}
```

### ElevenLabs IDs

The voices, environments, and background noises are all specified by their ElevenLabs IDs. If the ElevenLabs connector is configured, you should be able to use those APIs to
get appropriate IDs. If that connector is not configured, you can find these IDs in the ElevenLabs Studio web interface. The voice ID is found in the URL when you select a voice, for example `https://beta.elevenlabs.io/voice/<VOICE_ID>`. The environment and background noise IDs are found in the URL when you select an environment or background noise, for example `https://beta.elevenlabs.io/environment/<ENVIRONMENT_ID>`.

Voices differ a lot in volume. Before settling on them, check them with the `check-voice-volume` skill (`uv run jpn-lt voice_volume <VOICE_ID> [<VOICE_ID> ...]`) and pick voices with similar volumes.

### Style markup

ElevenLabs supports the use of square brackets to guide the styling of a given text. You may use this if it helps to indicate something that is otherwise not clear from the dialog, but it is not required.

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

## Upon Generation

You should expect that the user requesting the dialog is the one who will be tested by the dialog. Do not describe the contents or attributes of the dialog unless specifically asked. Summaries of the dialog can easily spoil the test, giving the listener information that they should have to pick up *during* the exercise.
