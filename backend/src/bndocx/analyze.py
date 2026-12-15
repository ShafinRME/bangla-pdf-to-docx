"""PDF analyzer: decides, page by page, what kind of content we are dealing with.

Page kinds and the pipeline each one will use:
  unicode  typed Unicode Bangla (maybe with English)   -> layout + Bangla repair  (Days 6-7)
  bijoy    legacy ANSI Bangla (SutonnyMJ etc.)          -> layout + Bijoy->Unicode (Day 5)
  latin    English / Latin-script text only             -> layout only
  scanned  page is an image (maybe with a hidden OCR layer) -> OCR (Day 9)
  graphics text drawn as vector shapes (no real letters) -> render + OCR
  empty    nothing to convert                           -> keep as blank page
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pymupdf

from .structure import body_font_size, count_columns, find_ruled_tables

UNICODE = "unicode"
BIJOY = "bijoy"
LATIN = "latin"
SCANNED = "scanned"
GRAPHICS = "graphics"
EMPTY = "empty"

PIPELINE = {
    UNICODE: "layout + Bangla repair",
    BIJOY: "layout + Bijoy->Unicode",
    LATIN: "layout",
    SCANNED: "OCR",
    GRAPHICS: "render + OCR",
    EMPTY: "blank page",
}

# Legacy (non-Unicode) Bangla font families. Their "OMJ" versions are Unicode, so excluded.
_LEGACY_NAMES = ("sutonnymj", "bijoy", "boishakhi", "chandrabati", "sushreemj", "nikoshban",
                 "kalpurushansi", "siyamrupaliansi", "shonarbangla")
_SUBSET_PREFIX = re.compile(r"^[A-Z]{6}\+")

# Characters that appear constantly in Bijoy-encoded text but rarely in real English
# (e.g. ‡ is the Bijoy code for the e-kar ে, ¨ for ্য, © for র্, Ô Õ for quotes).
_BIJOY_MARKERS = set("‡ˆ‰Š‹ŒÔÕ¨©ª«¯°±²³´µ¶·¸¹º»¼½¾¿ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÖ×ØÙÚÛÜÝÞßæ÷")
_BIJOY_WORDS = re.compile(r"\b(?:evsjv|Ges|Kiv|nq|Avi|Kv‡Q|†_‡K|Rb¨|K‡i|n‡e|Avwg|Zvi)\b")

# Pages whose images cover more than this share of the page are treated as scans,
# even if they carry text (that text is usually a hidden, low-quality OCR layer).
SCAN_COVERAGE = 0.85
MIN_TEXT_CHARS = 20
# A page with no text but many vector paths usually has its text converted to outlines.
MIN_GRAPHIC_PATHS = 200
# This many legacy-font characters means the page needs Bijoy conversion somewhere.
MIN_BIJOY_CHARS = 20


def clean_font_name(name: str) -> str:
    return _SUBSET_PREFIX.sub("", name or "")


def is_legacy_bangla_font(name: str) -> bool:
    raw = clean_font_name(name)
    n = raw.lower().replace(" ", "").replace("-", "").replace("_", "")
    if n.endswith("omj") or "omj," in n:
        return False
    # "ANSI" must be upper-case: lower-case matching would hit e.g. "LiberationSans-Italic".
    return (n.endswith("mj") or "mj," in n or "mjbold" in n or "ANSI" in raw
            or any(k in n for k in _LEGACY_NAMES))


def is_bangla_char(ch: str) -> bool:
    return "ঀ" <= ch <= "৿"


def looks_like_bijoy_text(text: str) -> bool:
    """True if Latin-looking text is really Bijoy-encoded Bangla."""
    letters = [c for c in text if not c.isspace()]
    if len(letters) < 10:
        return False
    markers = sum(c in _BIJOY_MARKERS for c in letters) / len(letters)
    words = len(_BIJOY_WORDS.findall(text))
    return markers > 0.03 or words >= 3


@dataclass
class PageInfo:
    number: int
    kind: str
    text_chars: int
    bangla_chars: int
    latin_chars: int
    bijoy_chars: int
    image_coverage: float
    fonts: list[str] = field(default_factory=list)
    # Structure hints (Day 4)
    width: float = 0.0           # pt, as displayed (rotation applied)
    height: float = 0.0
    rotation: int = 0
    images: int = 0
    columns: int = 1
    tables: list[list[float]] = field(default_factory=list)  # ruled-grid boxes, pt
    body_size: float = 0.0       # most common font size, pt
    hidden_text: bool = False    # scanned page that also carries a text layer (usually bad OCR)

    @property
    def orientation(self) -> str:
        return "landscape" if self.width > self.height else "portrait"

    @property
    def pipeline(self) -> str:
        return PIPELINE[self.kind]


@dataclass
class DocumentInfo:
    path: str
    pages: list[PageInfo]
    encrypted: bool = False
    error: str | None = None

    @property
    def kinds(self) -> Counter:
        return Counter(p.kind for p in self.pages)

    @property
    def main_kind(self) -> str:
        counts = self.kinds
        if not counts:
            return EMPTY
        if len(counts) > 1:
            content = {k: v for k, v in counts.items() if k != EMPTY}
            if len(content) > 1:
                return "mixed"
            counts = Counter(content) or counts
        return counts.most_common(1)[0][0]

    def to_dict(self) -> dict:
        return {"path": self.path, "encrypted": self.encrypted, "error": self.error,
                "main_kind": self.main_kind, "kinds": dict(self.kinds),
                "pages": [asdict(p) | {"pipeline": p.pipeline, "orientation": p.orientation}
                          for p in self.pages]}


def _image_coverage(page: pymupdf.Page) -> tuple[float, int]:
    """Share of the page covered by images, and how many images there are."""
    area = abs(page.rect)
    infos = page.get_image_info()
    if not area:
        return 0.0, len(infos)
    covered = sum(abs(pymupdf.Rect(info["bbox"]) & page.rect) for info in infos)
    return min(covered / area, 1.0), len(infos)


def analyze_page(page: pymupdf.Page) -> PageInfo:
    text_chars = bangla = latin = bijoy = 0
    font_chars: Counter = Counter()
    legacy_text: list[str] = []
    plain_latin_text: list[str] = []
    line_boxes: list[tuple[float, float, float, float]] = []
    size_chars: Counter = Counter()

    # TEXTFLAGS_TEXT leaves out image data: without it, scanned books are ~100x slower.
    for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]:
        for line in block.get("lines", []):
            if line["spans"] and any(s["text"].strip() for s in line["spans"]):
                line_boxes.append(tuple(line["bbox"]))
            for span in line["spans"]:
                text = span["text"]
                chars = [c for c in text if not c.isspace()]
                if not chars:
                    continue
                font = clean_font_name(span["font"])
                font_chars[font] += len(chars)
                size_chars[round(span["size"] * 2) / 2] += len(chars)
                text_chars += len(chars)
                if is_legacy_bangla_font(font):
                    bijoy += len(chars)
                    legacy_text.append(text)
                    continue
                b = sum(is_bangla_char(c) for c in chars)
                bangla += b
                latin += sum(c.isascii() and c.isalpha() for c in chars)
                if not b:
                    plain_latin_text.append(text)

    # Bijoy text can also come with an unknown/renamed font: check the Latin text itself.
    # Skipped when the page already has Unicode Bangla, where real English is far more likely.
    if not bangla and plain_latin_text and looks_like_bijoy_text(" ".join(plain_latin_text)):
        moved = sum(len([c for c in t if not c.isspace()]) for t in plain_latin_text)
        bijoy += moved
        latin = max(0, latin - moved)

    coverage, images = _image_coverage(page)
    letters = bangla + latin + bijoy
    if text_chars < MIN_TEXT_CHARS:
        if coverage > 0.3:
            kind = SCANNED
        elif len(page.get_cdrawings()) >= MIN_GRAPHIC_PATHS:
            kind = GRAPHICS
        else:
            kind = EMPTY
    elif coverage > SCAN_COVERAGE:
        kind = SCANNED
    elif bijoy >= MIN_BIJOY_CHARS or (bijoy and bijoy >= 0.3 * letters):
        kind = BIJOY
    elif bangla:
        kind = UNICODE
    else:
        kind = LATIN

    tables: list = []
    columns = 1
    if kind not in (SCANNED, EMPTY, GRAPHICS):
        tables = [[round(v, 1) for v in box] for box in find_ruled_tables(page)]
        columns = count_columns(line_boxes, exclude=[tuple(t) for t in tables])

    return PageInfo(
        number=page.number + 1,
        kind=kind,
        text_chars=text_chars,
        bangla_chars=bangla,
        latin_chars=latin,
        bijoy_chars=bijoy,
        image_coverage=round(coverage, 3),
        fonts=[f for f, _ in font_chars.most_common(5)],
        width=round(page.rect.width, 1),
        height=round(page.rect.height, 1),
        rotation=page.rotation,
        images=images,
        columns=columns,
        tables=tables,
        body_size=body_font_size(size_chars),
        hidden_text=kind == SCANNED and text_chars > 0,
    )


def analyze_pdf(path: str | Path, max_pages: int | None = None) -> DocumentInfo:
    path = Path(path)
    try:
        doc = pymupdf.open(path)
    except Exception as exc:  # corrupt or not a PDF
        return DocumentInfo(str(path), [], error=f"cannot open: {exc}")
    with doc:
        if doc.needs_pass and not doc.authenticate(""):
            return DocumentInfo(str(path), [], encrypted=True, error="password protected")
        pages = [analyze_page(doc[i]) for i in range(min(len(doc), max_pages or len(doc)))]
    return DocumentInfo(str(path), pages, encrypted=doc.is_encrypted)


def compress_ranges(numbers: list[int]) -> str:
    """[1,2,3,7,9,10] -> '1-3, 7, 9-10'"""
    out, start, prev = [], None, None
    for n in sorted(numbers):
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            out.append(f"{start}-{prev}" if start != prev else f"{start}")
            start = prev = n
    if start is not None:
        out.append(f"{start}-{prev}" if start != prev else f"{start}")
    return ", ".join(out)


def format_document(info: DocumentInfo, show_pages: bool = False) -> str:
    name = Path(info.path).name
    if info.error:
        return f"{name}\n  ERROR: {info.error}"
    lines = [f"{name}  ({len(info.pages)} pages)  ->  {info.main_kind.upper()}"]
    for kind, _ in info.kinds.most_common():
        nums = [p.number for p in info.pages if p.kind == kind]
        lines.append(f"  {kind:<8} pages {compress_ranges(nums):<22} -> {PIPELINE[kind]}")
    fonts = Counter(f for p in info.pages for f in p.fonts)
    if fonts:
        lines.append("  fonts: " + ", ".join(f for f, _ in fonts.most_common(6)))
    if show_pages:
        for p in info.pages:
            lines.append(f"    p{p.number:<4} {p.kind:<8} chars={p.text_chars:<6}"
                         f" bn={p.bangla_chars:<6} latin={p.latin_chars:<6}"
                         f" bijoy={p.bijoy_chars:<6}"
                         f" images={p.image_coverage:.0%}"
                         f" cols={p.columns} tables={len(p.tables)}"
                         f" size={p.body_size:g} {p.orientation}")
    return "\n".join(lines)
