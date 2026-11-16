from argparse import ArgumentParser

from jpn_listening_trainer.dialog_audio import generate_dialog_audio

def run_generate_dialog_audio(args):
    generate_dialog_audio(args.dialog, args.library)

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

    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()

