from collections import Counter

import pymupdf
import pytest

from bndocx.analyze import analyze_page
from bndocx.structure import body_font_size, count_columns, find_ruled_tables


def _page() -> tuple[pymupdf.Document, pymupdf.Page]:
    doc = pymupdf.open()
    return doc, doc.new_page(width=595, height=842)


def _grid(page, x0=72, y0=100, cols=4, rows=5, w=100, h=20, cell_by_cell=False):
    if cell_by_cell:  # like Word: every cell border drawn separately
        for r in range(rows):
            for c in range(cols):
                page.draw_rect(pymupdf.Rect(x0 + c * w, y0 + r * h, x0 + (c + 1) * w,
                                            y0 + (r + 1) * h), width=0.5)
        return
    for r in range(rows + 1):
        page.draw_line((x0, y0 + r * h), (x0 + cols * w, y0 + r * h))
    for c in range(cols + 1):
        page.draw_line((x0 + c * w, y0), (x0 + c * w, y0 + rows * h))


@pytest.mark.parametrize("cell_by_cell", [False, True])
def test_ruled_table_found(cell_by_cell):
    _, page = _page()
    _grid(page, cell_by_cell=cell_by_cell)
    tables = find_ruled_tables(page)
    assert len(tables) == 1
    x0, y0, x1, y1 = tables[0]
    assert abs(x0 - 72) < 2 and abs(x1 - 472) < 2 and abs(y0 - 100) < 2 and abs(y1 - 200) < 2


def test_cell_pieces_with_merged_row_are_one_table():
    _, page = _page()
    _grid(page, y0=100, rows=4, cell_by_cell=True)
    # a full-width merged row: only its outer border, no inner column rules
    page.draw_rect(pymupdf.Rect(72, 180, 472, 200), width=0.5)
    _grid(page, y0=200, rows=4, cell_by_cell=True)
    assert len(find_ruled_tables(page)) == 1


def test_two_separate_tables():
    _, page = _page()
    _grid(page, y0=100)
    _grid(page, y0=400)
    assert len(find_ruled_tables(page)) == 2


def test_underlines_and_boxes_are_not_tables():
    _, page = _page()
    for y in (100, 140, 180, 220):  # separator lines
        page.draw_line((72, y), (520, y))
    page.draw_rect(pymupdf.Rect(72, 300, 520, 400))  # one bordered box
    assert find_ruled_tables(page) == []


def _line_boxes(columns: int, n: int = 30) -> list[tuple[float, float, float, float]]:
    width = 450 / columns
    boxes = []
    for c in range(columns):
        x0 = 72 + c * width
        for i in range(n):
            boxes.append((x0, 100 + i * 14, x0 + width - 20, 110 + i * 14))
    return boxes


@pytest.mark.parametrize("columns", [1, 2, 3])
def test_count_columns(columns):
    assert count_columns(_line_boxes(columns)) == columns


def test_full_width_title_does_not_hide_columns():
    boxes = _line_boxes(2) + [(72, 80, 522, 92)]
    assert count_columns(boxes) == 2


def test_lines_inside_tables_are_ignored():
    boxes = _line_boxes(3)
    assert count_columns(boxes, exclude=[(60, 90, 530, 600)]) == 1


def test_body_font_size():
    assert body_font_size(Counter({11.0: 900, 16.0: 40, 9.0: 30})) == 11.0
    assert body_font_size(Counter()) == 0.0


def test_analyze_page_structure_fields():
    doc = pymupdf.open()
    page = doc.new_page(width=842, height=595)  # landscape A4
    for i in range(10):
        page.insert_text((72, 80 + i * 14), f"English text line number {i} for the test",
                         fontsize=11)
    _grid(page, y0=300)
    info = analyze_page(page)
    assert info.orientation == "landscape"
    assert len(info.tables) == 1
    assert info.body_size == 11.0
    assert info.columns == 1
