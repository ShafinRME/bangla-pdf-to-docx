import pytest

from bndocx import __version__, cli, doctor
from bndocx.config import Settings


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_no_command_prints_help(capsys):
    assert cli.main([]) == 0
    assert "doctor" in capsys.readouterr().out


def test_doctor_runs_offline(capsys, monkeypatch):
    monkeypatch.setattr(cli, "load_settings", lambda: Settings())
    code = cli.main(["doctor"])
    out = capsys.readouterr().out
    assert "Python" in out and "PyMuPDF" in out and "Gemini" in out
    assert code == 0  # optional items only warn; required packages are installed in tests


def test_doctor_fails_when_required_package_missing(monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_settings", lambda: Settings())
    real = doctor.check_package
    monkeypatch.setattr(doctor, "check_package",
                        lambda dist, label: doctor.Check(label, doctor.FAIL, "missing")
                        if dist == "pymupdf" else real(dist, label))
    assert cli.main(["doctor"]) == 1


def test_gemini_check_without_key_is_only_a_warning():
    assert doctor.check_gemini(Settings()).status == doctor.WARN


def test_gemini_check_with_key_offline_does_not_call_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network must not be used offline")
    monkeypatch.setattr(doctor.urllib.request, "urlopen", boom)
    result = doctor.check_gemini(Settings(gemini_api_key="x"), online=False)
    assert result.status == doctor.OK
