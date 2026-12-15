import pytest

from bndocx import cli
from bndocx.analyze import (
    BIJOY,
    EMPTY,
    GRAPHICS,
    LATIN,
    SCANNED,
    UNICODE,
    DocumentInfo,
    PageInfo,
)
from bndocx.router import (
    AUTO_SURYA_MAX_PAGES,
    BLANK,
    OCR_GEMINI,
    OCR_SURYA,
    OCR_TESSERACT,
    TEXT,
    TEXT_BIJOY,
    Engines,
    format_plan,
    plan_document,
)

ALL = Engines(tesseract=True, surya=True, gemini=True)


def _doc(*kinds, hidden=False) -> DocumentInfo:
    pages = [PageInfo(number=i + 1, kind=k, text_chars=0, bangla_chars=0, latin_chars=0,
                      bijoy_chars=0, image_coverage=0.0, hidden_text=hidden and k == SCANNED)
             for i, k in enumerate(kinds)]
    return DocumentInfo("doc.pdf", pages)


def _methods(plan):
    return [p.method for p in plan.pages]


def test_digital_pages_never_use_ocr():
    plan = plan_document(_doc(UNICODE, BIJOY, LATIN, EMPTY), "high", ALL)
    assert _methods(plan) == [TEXT, TEXT_BIJOY, TEXT, BLANK]
    assert plan.ocr_pages == 0


@pytest.mark.parametrize("mode, expected", [
    ("best", OCR_SURYA), ("fast", OCR_TESSERACT), ("high", OCR_GEMINI), ("auto", OCR_SURYA),
])
def test_mode_picks_engine(mode, expected):
    assert _methods(plan_document(_doc(SCANNED), mode, ALL)) == [expected]


def test_auto_uses_tesseract_for_long_scans():
    plan = plan_document(_doc(*[SCANNED] * (AUTO_SURYA_MAX_PAGES + 1)), "auto", ALL)
    assert set(_methods(plan)) == {OCR_TESSERACT}


def test_fallback_chain_when_engines_missing():
    only_tesseract = Engines(tesseract=True)
    plan = plan_document(_doc(SCANNED), "high", only_tesseract)
    assert _methods(plan) == [OCR_TESSERACT]
    assert any("gemini, surya not available" in w for w in plan.warnings)


def test_no_engine_keeps_scans_as_images():
    plan = plan_document(_doc(SCANNED, UNICODE), "auto", Engines(tesseract=False))
    assert _methods(plan) == [BLANK, TEXT]
    assert plan.pages[0].render_first
    assert any("cannot be read" in w for w in plan.warnings)


def test_gemini_quota_splits_document():
    engines = Engines(tesseract=True, surya=True, gemini=True, gemini_pages_left=2)
    plan = plan_document(_doc(SCANNED, SCANNED, SCANNED, SCANNED), "high", engines)
    assert _methods(plan) == [OCR_GEMINI, OCR_GEMINI, OCR_SURYA, OCR_SURYA]
    assert any("quota" in w for w in plan.warnings)


def test_graphics_pages_are_rendered_then_ocr():
    plan = plan_document(_doc(GRAPHICS), "fast", ALL)
    assert plan.pages[0].method == OCR_TESSERACT and plan.pages[0].render_first


def test_hidden_text_warning():
    plan = plan_document(_doc(SCANNED, hidden=True), "fast", ALL)
    assert any("hidden text layer" in w for w in plan.warnings)


def test_max_pages_limit():
    plan = plan_document(_doc(UNICODE, UNICODE, UNICODE), "auto", ALL, max_pages=2)
    assert len(plan.pages) == 2
    assert any("first 2 of 3" in w for w in plan.warnings)


def test_error_document_and_bad_mode():
    bad = DocumentInfo("x.pdf", [], error="password protected")
    assert plan_document(bad).error == "password protected"
    assert "ERROR" in format_plan(plan_document(bad))
    with pytest.raises(ValueError):
        plan_document(_doc(UNICODE), "turbo")


def test_estimate_and_dict():
    plan = plan_document(_doc(UNICODE, SCANNED), "fast", ALL)
    data = plan.to_dict()
    assert data["ocr_pages"] == 1
    assert data["methods"] == {TEXT: 1, OCR_TESSERACT: 1}
    assert plan.estimated_seconds > 0


def test_cli_plan_with_pretend_engines(capsys, tmp_path):
    import pymupdf
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Plain English text for the plan command test.")
    path = tmp_path / "a.pdf"
    doc.save(path)
    assert cli.main(["plan", str(path), "--mode", "fast", "--engines", "tesseract"]) == 0
    out = capsys.readouterr().out
    assert "OCR engines available: tesseract" in out and "text" in out
