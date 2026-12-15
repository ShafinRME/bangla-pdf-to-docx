import json
from pathlib import Path

import pymupdf
import pytest

from bndocx import cli
from bndocx.analyze import (
    BIJOY,
    EMPTY,
    GRAPHICS,
    LATIN,
    SCANNED,
    UNICODE,
    analyze_pdf,
    compress_ranges,
    is_legacy_bangla_font,
    looks_like_bijoy_text,
)

GENERATED = Path(__file__).resolve().parents[2] / "samples" / "generated"


# ---------- font names ----------

@pytest.mark.parametrize("name", [
    "SutonnyMJ", "ABCDEF+SutonnyMJ", "SutonnyMJ,Bold", "SutonnyMJ-Bold", "KongshoMJBold",
    "Kalpurush ANSI", "SiyamRupaliANSI", "Boishakhi",
])
def test_legacy_fonts_detected(name):
    assert is_legacy_bangla_font(name)


@pytest.mark.parametrize("name", [
    "SutonnyOMJ", "Kalpurush", "NirmalaUI", "NotoSansBengali-Regular", "TimesNewRoman",
    "LiberationSans-Italic",  # regression: lower-case "sansi" once matched "ansi"
    "Calibri", "ArialMT",
])
def test_unicode_and_latin_fonts_not_legacy(name):
    assert not is_legacy_bangla_font(name)


# ---------- Bijoy text heuristic ----------

def test_bijoy_text_detected():
    # "আমি বাংলাদেশে থাকি এবং বাংলায় কথা বলি" typed with the Bijoy layout
    assert looks_like_bijoy_text("Avwg evsjv‡`‡k _vwK Ges evsjvq K_v ewj|")


@pytest.mark.parametrize("text", [
    "The quick brown fox jumps over the lazy dog.",
    "Oxford University Press (2001), ISBN 978-0-19-565, pp. 12-34.",
    "short",
])
def test_english_text_not_bijoy(text):
    assert not looks_like_bijoy_text(text)


def test_compress_ranges():
    assert compress_ranges([1, 2, 3, 7, 9, 10]) == "1-3, 7, 9-10"
    assert compress_ranges([]) == ""


# ---------- whole PDFs built in the test ----------

def _save(doc: pymupdf.Document, tmp_path: Path, name: str) -> Path:
    path = tmp_path / name
    doc.save(path)
    return path


def test_latin_empty_scanned_graphics_pages(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Plain English text for the analyzer test. " * 3)
    doc.new_page()  # empty
    pix = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 200, 280), False)
    pix.clear_with(200)
    scan = doc.new_page()
    scan.insert_image(scan.rect, pixmap=pix)
    drawn = doc.new_page()
    for i in range(250):  # text converted to outlines looks like many small paths
        drawn.draw_line((50 + i, 100), (52 + i, 110))
    info = analyze_pdf(_save(doc, tmp_path, "pages.pdf"))
    assert [p.kind for p in info.pages] == [LATIN, EMPTY, SCANNED, GRAPHICS]
    assert info.main_kind == "mixed"


def test_bijoy_text_with_unknown_font_name(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Avwg evsjv‡`‡k _vwK Ges evsjvq K_v ewj| Zvi Kv‡Q hvb|")
    info = analyze_pdf(_save(doc, tmp_path, "bijoy.pdf"))
    assert info.pages[0].kind == BIJOY


def test_password_protected(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "secret")
    path = tmp_path / "locked.pdf"
    doc.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    info = analyze_pdf(path)
    assert info.encrypted and info.error == "password protected"


def test_not_a_pdf(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"this is not a pdf")
    assert analyze_pdf(bad).error


# ---------- generated sample files (committed in samples/generated) ----------

needs_samples = pytest.mark.skipif(not GENERATED.is_dir(), reason="samples/generated missing")


@needs_samples
@pytest.mark.parametrize("name, kind", [
    ("unicode_mixed.pdf", UNICODE),
    ("unicode_conjuncts.pdf", UNICODE),
    ("scanned_clean.pdf", SCANNED),
    ("scanned_noisy.pdf", SCANNED),
])
def test_generated_samples(name, kind):
    info = analyze_pdf(GENERATED / name)
    assert info.main_kind == kind


@needs_samples
def test_cli_analyze_json(capsys):
    assert cli.main(["analyze", str(GENERATED), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    kinds = {Path(d["path"]).name: d["main_kind"] for d in data}
    assert kinds["unicode_mixed.pdf"] == UNICODE
    assert kinds["scanned_noisy.pdf"] == SCANNED
    assert all("pipeline" in p for d in data for p in d["pages"])


def test_cli_analyze_no_files(tmp_path, capsys):
    assert cli.main(["analyze", str(tmp_path)]) == 1
