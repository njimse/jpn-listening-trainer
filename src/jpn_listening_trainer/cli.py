from argparse import ArgumentParser

from jpn_listening_trainer.dialog_audio import generate_dialog_audio, split_dialog_audio
from jpn_listening_trainer.quiz import generate_quiz_html

def run_generate_dialog_audio(args):
    generate_dialog_audio(args.dialog, args.library)

def run_split_dialog_audio(args):
    split_dialog_audio(args.dialog, args.timing, args.audio, args.output)

def run_generate_quiz(args):
    generate_quiz_html(args.dialog, args.audio, args.output, embed_audio=not args.link_audio)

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
    split_dialog.set_defaults(func=run_split_dialog_audio)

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
    quiz.set_defaults(func=run_generate_quiz)

    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()

