"""Command-line entry point: ``bndocx``."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .config import load_settings
from .doctor import FAIL, format_report, run_checks


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bndocx",
        description="Convert PDF to DOCX with correct Bangla + English text and fonts.",
    )
    parser.add_argument("--version", action="version", version=f"bndocx {__version__}")
    sub = parser.add_subparsers(dest="command")

    doctor = sub.add_parser("doctor", help="check that this machine is ready")
    doctor.add_argument("--online", action="store_true",
                        help="also test the Gemini key with Google (uses no generation quota)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "doctor":
        checks = run_checks(load_settings(), online=args.online)
        print(format_report(checks))
        return 1 if any(c.status == FAIL for c in checks) else 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
