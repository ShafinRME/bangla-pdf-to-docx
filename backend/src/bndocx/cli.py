"""Command-line entry point: ``bndocx``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .analyze import analyze_pdf, format_document
from .config import load_settings
from .doctor import FAIL, format_report, run_checks
from .router import AUTO, MODES, Engines, detect_engines, format_plan, plan_document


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

    analyze = sub.add_parser("analyze", help="detect the type of every page in PDF files")
    analyze.add_argument("paths", nargs="+", type=Path, help="PDF files or folders")
    analyze.add_argument("--pages", action="store_true", help="show details for every page")
    analyze.add_argument("--json", action="store_true", help="print machine-readable JSON")

    plan = sub.add_parser("plan", help="show how every page would be converted")
    plan.add_argument("paths", nargs="+", type=Path, help="PDF files or folders")
    plan.add_argument("--mode", choices=MODES, default=AUTO,
                      help="auto (default), best (Surya), fast (Tesseract), high (Gemini)")
    plan.add_argument("--engines", help="pretend only these engines exist, e.g. tesseract,gemini")
    plan.add_argument("--json", action="store_true", help="print machine-readable JSON")
    return parser


def _collect_pdfs(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        if p.is_dir():
            files.extend(sorted(f for f in p.rglob("*") if f.suffix.lower() == ".pdf"))
        else:
            files.append(p)
    return files


def run_analyze(args: argparse.Namespace) -> int:
    files = _collect_pdfs(args.paths)
    if not files:
        print("No PDF files found.", file=sys.stderr)
        return 1
    results = [analyze_pdf(f) for f in files]
    if args.json:
        print(json.dumps([r.to_dict() for r in results], ensure_ascii=False, indent=2))
    else:
        print("\n\n".join(format_document(r, show_pages=args.pages) for r in results))
    return 1 if any(r.error for r in results) else 0


def run_plan(args: argparse.Namespace) -> int:
    files = _collect_pdfs(args.paths)
    if not files:
        print("No PDF files found.", file=sys.stderr)
        return 1
    settings = load_settings()
    if args.engines:
        names = {n.strip().lower() for n in args.engines.split(",")}
        engines = Engines(tesseract="tesseract" in names, surya="surya" in names,
                          gemini="gemini" in names)
    else:
        engines = detect_engines(settings)
    plans = [plan_document(analyze_pdf(f), args.mode, engines, settings.max_pages) for f in files]
    if args.json:
        print(json.dumps([p.to_dict() for p in plans], ensure_ascii=False, indent=2))
    else:
        available = [n for n in ("tesseract", "surya", "gemini") if getattr(engines, n)]
        print(f"OCR engines available: {', '.join(available) or 'none'}\n")
        print("\n\n".join(format_plan(p) for p in plans))
    return 1 if any(p.error for p in plans) else 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "doctor":
        checks = run_checks(load_settings(), online=args.online)
        print(format_report(checks))
        return 1 if any(c.status == FAIL for c in checks) else 0
    if args.command == "analyze":
        return run_analyze(args)
    if args.command == "plan":
        return run_plan(args)

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
