from pathlib import Path

import pytest

from bndocx.config import Settings, load_settings

ENV_VARS = ("GEMINI_API_KEY", "GEMINI_MODEL", "MAX_UPLOAD_MB", "MAX_PAGES", "TESSERACT_CMD",
            "SURYA_INFERENCE_URL")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_defaults_without_env_file(tmp_path: Path):
    settings = load_settings(tmp_path / "missing.env")
    assert settings == Settings()
    assert settings.high_accuracy_available is False


def test_reads_env_file(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=test-key-123\nMAX_PAGES=10\n", encoding="utf-8")
    settings = load_settings(env)
    assert settings.gemini_api_key == "test-key-123"
    assert settings.max_pages == 10
    assert settings.high_accuracy_available is True


def test_environment_overrides_file(tmp_path: Path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("GEMINI_MODEL=from-file\n", encoding="utf-8")
    monkeypatch.setenv("GEMINI_MODEL", "from-env")
    assert load_settings(env).gemini_model == "from-env"


def test_empty_key_means_no_high_accuracy(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=\n", encoding="utf-8")
    assert load_settings(env).gemini_api_key is None


def test_bad_number_falls_back_to_default(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text("MAX_UPLOAD_MB=lots\n", encoding="utf-8")
    assert load_settings(env).max_upload_mb == Settings.max_upload_mb


def test_key_never_appears_in_repr(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=super-secret-value\n", encoding="utf-8")
    assert "super-secret-value" not in repr(load_settings(env))
