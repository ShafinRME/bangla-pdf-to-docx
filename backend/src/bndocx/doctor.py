"""``bndocx doctor``: checks that this machine has what the converter needs.

Each check returns OK, WARN (optional or needed in a later step) or FAIL (required now).
"""

from __future__ import annotations

import importlib.metadata
import json
import os
import platform
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .config import Settings
from .tools import find_tesseract

OK, WARN, FAIL = "OK", "WARN", "FAIL"

# Bangla fonts we can use in output DOCX files (file-name fragments, lowercase).
BANGLA_FONT_HINTS = ("nirmala", "vrinda", "notosansbengali", "notoserifbengali", "kalpurush",
                     "solaimanlipi", "hindsiliguri", "lohit-bengali", "lohit_bn")


@dataclass(frozen=True)
class Check:
    name: str
    status: str
    detail: str


def check_python() -> Check:
    # pip already refuses to install on Python < 3.11 (requires-python), so this only reports.
    return Check("Python", OK, platform.python_version())


def check_package(dist: str, label: str) -> Check:
    try:
        return Check(label, OK, importlib.metadata.version(dist))
    except importlib.metadata.PackageNotFoundError:
        return Check(label, FAIL, f"not installed (pip install {dist})")


def check_tesseract(settings: Settings | None = None) -> Check:
    exe = find_tesseract(settings.tesseract_cmd if settings else None)
    if not exe:
        return Check("Tesseract OCR", WARN, "not installed (free OCR for scanned pages)")
    try:
        out = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, timeout=20)
        # Windows prints "script\Bengali", Linux "script/Bengali"; keep plain names too.
        langs = set((out.stdout + out.stderr).replace("\\", "/").split())
        ver = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20)
        version = (ver.stdout or ver.stderr).split()[1] if (ver.stdout or ver.stderr) else "?"
    except (OSError, subprocess.SubprocessError) as exc:
        return Check("Tesseract OCR", WARN, f"found but could not run: {exc}")
    missing = [lang for lang in ("ben", "eng") if lang not in langs]
    if missing:
        return Check("Tesseract OCR", WARN, f"missing language data: {', '.join(missing)}")
    extra = " + script/Bengali" if "script/Bengali" in langs else ""
    return Check("Tesseract OCR", OK, f"{version}: ben + eng{extra}")


def _font_dirs() -> list[Path]:
    dirs = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".fonts",
            Path("/Library/Fonts"), Path.home() / "Library/Fonts"]
    if sys.platform == "win32":
        windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
        dirs = [windir / "Fonts",
                Path.home() / "AppData/Local/Microsoft/Windows/Fonts"] + dirs
    return [d for d in dirs if d.is_dir()]


def check_bangla_fonts() -> Check:
    found: set[str] = set()
    for folder in _font_dirs():
        for path in folder.rglob("*"):
            name = path.name.lower().replace(" ", "")
            if path.suffix.lower() in (".ttf", ".otf", ".ttc"):
                found.update(h for h in BANGLA_FONT_HINTS if h in name)
    if found:
        return Check("Bangla fonts", OK, ", ".join(sorted(found)))
    return Check("Bangla fonts", WARN, "none found (install Noto Sans Bengali or Kalpurush)")


def check_gemini(settings: Settings, online: bool = False) -> Check:
    if not settings.gemini_api_key:
        return Check("Gemini (optional)", WARN, "no key: High accuracy mode off")
    if not online:
        return Check("Gemini (optional)", OK, "key configured (use --online to test it)")
    request = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
        headers={"x-goog-api-key": settings.gemini_api_key},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            models = json.load(response).get("models", [])
    except urllib.error.HTTPError as exc:
        return Check("Gemini (optional)", WARN, f"key rejected (HTTP {exc.code})")
    except (urllib.error.URLError, TimeoutError) as exc:
        return Check("Gemini (optional)", WARN, f"could not reach Google: {exc}")
    wanted = settings.gemini_model
    names = {m.get("name", "").removeprefix("models/") for m in models}
    if wanted not in names:
        return Check("Gemini (optional)", WARN, f"key works, but model '{wanted}' not found")
    return Check("Gemini (optional)", OK, f"key works, model '{wanted}' available")


def run_checks(settings: Settings, online: bool = False) -> list[Check]:
    return [
        check_python(),
        check_package("pymupdf", "PyMuPDF"),
        check_package("python-docx", "python-docx"),
        check_tesseract(settings),
        check_bangla_fonts(),
        check_gemini(settings, online=online),
    ]


def format_report(checks: list[Check]) -> str:
    width = max(len(c.name) for c in checks)
    return "\n".join(f"[{c.status:<4}] {c.name:<{width}}  {c.detail}" for c in checks)
