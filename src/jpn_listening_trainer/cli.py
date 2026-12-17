import json
import sys
from argparse import ArgumentParser

from jpn_listening_trainer.dialog_audio import generate_dialog_audio, split_dialog_audio
from jpn_listening_trainer.audio_effects import get_catalog
from jpn_listening_trainer.quiz import generate_quiz_html
from jpn_listening_trainer.quiz_server import serve_quizzes
from jpn_listening_trainer.transcribe import generate_transcription_html
from jpn_listening_trainer.voice_volume import DEFAULT_CACHE, check_voice_volumes

def run_generate_dialog_audio(args):
    generate_dialog_audio(args.dialog, args.library, args.mode == "dialog")

def run_split_dialog_audio(args):
    split_dialog_audio(args.dialog, args.timing, args.audio, args.output, args.turn_id)

def run_get_effects_catalog(args):
    get_catalog(args.output)

def run_voice_volume(args):
    results = check_voice_volumes(args.voice_id, args.cache, args.refresh)
    # The sample text and model only matter for invalidating the cache
    for result in results.values():
        result.pop("text", None)
        result.pop("model_id", None)
    # Plain ASCII JSON, so it survives a redirected Windows console
    print(json.dumps(results, indent=2))
    if any("error" in result for result in results.values()):
        sys.exit(1)

def run_serve(args):
    serve_quizzes(args.directory, args.port, open_browser=not args.no_open)

def run_generate_transcription(args):
    generate_transcription_html(args.dialog, args.output)

def run_generate_quiz(args):
    generate_quiz_html(
        args.dialog,
        args.audio,
        args.output,
        embed_audio=not args.link_audio,
        single_play=not args.multi_play,
    )

def run_force_align(args):
    import sys
    from jpn_listening_trainer.forced_alignment import force_align_dialog
    # The comparison includes Japanese text, which a redirected Windows console can't encode
    sys.stdout.reconfigure(encoding="utf-8")
    force_align_dialog(args.dialog, args.timing, args.audio, args.output, args.turn_id, args.reuse, args.padding)

def main():
    parser = ArgumentParser(description="Japanese Listening Trainer CLI")

    subparsers = parser.add_subparsers(help='subcommand help', required=True)

    dialog_audio = subparsers.add_parser('dialog_audio', help='Generate audio for a dialog script')
    dialog_audio.add_argument(
        "-d", "--dialog",
        help="Path to the dialog file",
        required=True,
    )
    dialog_audio.add_argument(
        "-l", "--library",
        help="Path to the library to use for caching audio files",
        required=True,
    )
    dialog_audio.add_argument(
        "--mode", choices=["dialog", "turns"], default="dialog",
        help="Generate the audio as a single dialog or turn-by-turn"
    )
    dialog_audio.set_defaults(func=run_generate_dialog_audio)

    split_dialog = subparsers.add_parser('split_dialog', help='Generate the segmented audio files for a dialog')
    split_dialog.add_argument(
        "-d", "--dialog",
        help="Path to the input dialog file",
    )
    split_dialog.add_argument(
        "-t", "--timing",
        help="Path to the dialog timing file"
    )
    split_dialog.add_argument(
        '-a', '--audio',
        help="Path to the dialog audio file"
    )
    split_dialog.add_argument(
        "-o", "--output",
        help="Path to the output directory"
    )
    split_dialog.add_argument(
        '--turn-id', type=int,
        help='Turn index to split'
    )
    split_dialog.set_defaults(func=run_split_dialog_audio)

    effects_catalog = subparsers.add_parser('catalog', help='List out audio effects catalog')
    effects_catalog.add_argument('-o', '--output', help='Path to the output JSON file where the catalog will be written')
    effects_catalog.set_defaults(func=run_get_effects_catalog)

    voice_volume = subparsers.add_parser(
        'voice_volume',
        help='Measure the volume of ElevenLabs voices (results are cached for a week)',
    )
    voice_volume.add_argument("voice_id", nargs="+", help="ElevenLabs voice ID(s) to check")
    voice_volume.add_argument(
        "-c", "--cache",
        default=DEFAULT_CACHE,
        help=f"Path to the cache file (default: {DEFAULT_CACHE.as_posix()})",
    )
    voice_volume.add_argument(
        "--refresh",
        action="store_true",
        help="Measure again even if there is a recent cached value",
    )
    voice_volume.set_defaults(func=run_voice_volume)

    quiz = subparsers.add_parser('quiz', help='Generate an HTML quiz page for a dialog')
    quiz.add_argument(
        "-d", "--dialog",
        help="Path to the dialog JSON file",
        required=True,
    )
    quiz.add_argument(
        "-a", "--audio",
        help="Path to the dialog audio file",
        required=True,
    )
    quiz.add_argument(
        "-o", "--output",
        help="Path to the HTML file to write",
        required=True,
    )
    quiz.add_argument(
        "--link-audio",
        action="store_true",
        help="Reference the audio file by relative path instead of embedding it in the HTML",
    )
    quiz.add_argument(
        "--multi-play",
        action="store_true",
        help="Allow the audio to be replayed and seeked freely "
             "(default: it can be played only once, with pause but no rewinding)",
    )
    quiz.set_defaults(func=run_generate_quiz)

    transcribe = subparsers.add_parser(
        'transcribe',
        help='Generate an HTML transcription page from a dialog\'s segment audio',
    )
    transcribe.add_argument(
        "-d", "--dialog",
        help="Dialog folder (or its dialog.json) that has been through split_dialog",
        required=True,
    )
    transcribe.add_argument(
        "-o", "--output",
        help="Path to the HTML file to write (default: transcribe.html in the dialog folder)",
    )
    transcribe.set_defaults(func=run_generate_transcription)

    serve = subparsers.add_parser(
        'serve',
        help='Serve quiz/transcription pages locally so results are saved next to each HTML file',
    )
    serve.add_argument(
        "-d", "--directory",
        default=".",
        help="Dialog folder to serve, or a specific quiz .html file in it (default: current "
             "directory). Opens quiz.html if present, else the folder's only .html file, "
             "else a file listing",
    )
    serve.add_argument(
        "--no-open",
        action="store_true",
        help="Don't open the quiz in a browser automatically",
    )
    serve.add_argument(
        "-p", "--port",
        type=int,
        default=8000,
        help="Port to listen on (default: 8000; a free port is used if it's taken)",
    )
    serve.set_defaults(func=run_serve)

    force_align = subparsers.add_parser(
        'force_align',
        help='Compare the forced alignment used for splitting with the original generation timings '
             '(existing files are not changed)',
    )
    force_align.add_argument(
        "-d", "--dialog",
        help="Path to the dialog JSON file",
        required=True,
    )
    force_align.add_argument(
        "-t", "--timing",
        help="Path to the timing file (default: dialog_timing.json next to the dialog)",
    )
    force_align.add_argument(
        "-a", "--audio",
        help="Path to the audio file (default: dialog.mp3 next to the dialog)",
    )
    force_align.add_argument(
        "-o", "--output",
        help="Path to the output directory (default: forced_alignment next to the dialog)",
    )
    force_align.add_argument(
        "--turn-id", type=int,
        help="Only output this turn (required if the timing and audio are for a single turn)",
    )
    force_align.add_argument(
        "--reuse", action="store_true",
        help="Reuse the API response saved in the output directory by a previous run",
    )
    force_align.add_argument(
        "--padding", type=int, default=150,
        help="Milliseconds of audio to keep on each side of a segment, up to halfway to the next "
             "one (default: 150)",
    )
    force_align.set_defaults(func=run_force_align)

    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()

