"""Locating external programs (Tesseract) on Windows, Linux and macOS."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

WINDOWS_TESSERACT = [
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tesseract-OCR" / "tesseract.exe",
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    / "Tesseract-OCR" / "tesseract.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe",
]


def find_tesseract(configured: str | None = None) -> str | None:
    """Return the Tesseract executable: TESSERACT_CMD setting, then PATH, then install folders."""
    if configured:
        return configured if Path(configured).is_file() else shutil.which(configured)
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in WINDOWS_TESSERACT:
        if candidate.is_file():
            return str(candidate)
    return None


def find_llama_server() -> str | None:
    """llama-server (llama.cpp) runs the Surya model on CPU."""
    found = shutil.which("llama-server")
    if found:
        return found
    repo = Path(__file__).resolve().parents[3]
    local = repo / "bench" / "tools" / "llama" / "llama-server.exe"  # Windows dev copy (Day 3)
    return str(local) if local.is_file() else None

