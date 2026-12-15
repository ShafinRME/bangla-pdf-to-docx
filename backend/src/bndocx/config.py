"""Settings loaded from environment variables and the optional ``backend/.env`` file.

Every setting has a safe default, so the app works with no ``.env`` at all.
The Gemini key is optional: without it, "High accuracy" mode is simply off.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_ENV_FILE = BACKEND_DIR / ".env"


@dataclass(frozen=True)
class Settings:
    # repr=False keeps the secret out of logs, tracebacks and error messages.
    gemini_api_key: str | None = field(default=None, repr=False)
    gemini_model: str = "gemini-flash-lite-latest"  # chosen on Day 3 (docs/decision-engines.md)
    tesseract_cmd: str | None = None  # None: find it on PATH or in the usual install folder
    surya_url: str | None = None      # running llama-server for Surya, e.g. http://127.0.0.1:8765
    max_upload_mb: int = 50
    max_pages: int = 300

    @property
    def high_accuracy_available(self) -> bool:
        return bool(self.gemini_api_key)


def _to_int(value: str | None, default: int) -> int:
    try:
        return int(value) if value not in (None, "") else default
    except ValueError:
        return default


def load_settings(env_file: Path | None = DEFAULT_ENV_FILE) -> Settings:
    """Read settings. Real environment variables win over values in the .env file."""
    file_values: dict[str, str | None] = {}
    if env_file is not None and Path(env_file).is_file():
        file_values = dotenv_values(env_file)

    def get(name: str) -> str | None:
        value = os.environ.get(name, file_values.get(name))
        return value.strip() if isinstance(value, str) else None

    return Settings(
        gemini_api_key=get("GEMINI_API_KEY") or None,
        gemini_model=get("GEMINI_MODEL") or Settings.gemini_model,
        tesseract_cmd=get("TESSERACT_CMD") or None,
        surya_url=get("SURYA_INFERENCE_URL") or None,
        max_upload_mb=_to_int(get("MAX_UPLOAD_MB"), Settings.max_upload_mb),
        max_pages=_to_int(get("MAX_PAGES"), Settings.max_pages),
    )
