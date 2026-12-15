"""Page router: turns the analyzer's findings into a conversion plan for every page.

Modes (chosen by the user, see docs/decision-engines.md):
  auto  digital pages: text layer; scanned pages: Surya if there are few of them, else Tesseract
  best  scanned pages with Surya (most accurate free engine, ~2-5 min/page on CPU)
  fast  scanned pages with Tesseract (~5 s/page)
  high  scanned pages with Gemini Flash-Lite (cloud, needs a key and free quota)

If the chosen engine is not available, the router falls back along: gemini -> surya -> tesseract.
Digital pages never use OCR, whatever the mode.
"""

from __future__ import annotations

import importlib.util
from dataclasses import asdict, dataclass, field

from .analyze import BIJOY, EMPTY, GRAPHICS, LATIN, SCANNED, UNICODE, DocumentInfo, PageInfo
from .config import Settings
from .tools import find_llama_server, find_tesseract

AUTO, BEST, FAST, HIGH = "auto", "best", "fast", "high"
MODES = (AUTO, BEST, FAST, HIGH)

# Methods
TEXT = "text"               # read the PDF's own text layer
TEXT_BIJOY = "text+bijoy"   # text layer, converted from Bijoy to Unicode
OCR_SURYA = "ocr:surya"
OCR_TESSERACT = "ocr:tesseract"
OCR_GEMINI = "ocr:gemini"
BLANK = "blank"

ENGINE_OF = {OCR_SURYA: "surya", OCR_TESSERACT: "tesseract", OCR_GEMINI: "gemini"}

# Rough seconds per page, used only for the time estimate shown to users (measured on Day 3).
SECONDS = {TEXT: 0.5, TEXT_BIJOY: 0.5, BLANK: 0.0,
           OCR_SURYA: 150.0, OCR_TESSERACT: 5.0, OCR_GEMINI: 4.0}

# In auto mode, Surya is used when a document has at most this many pages needing OCR.
AUTO_SURYA_MAX_PAGES = 20


@dataclass(frozen=True)
class Engines:
    """Which OCR engines can run right now."""
    tesseract: bool = True
    surya: bool = False
    gemini: bool = False
    gemini_pages_left: int | None = None  # remaining free quota today, if known

    def has(self, method: str) -> bool:
        return bool(getattr(self, ENGINE_OF[method]))


@dataclass
class PagePlan:
    number: int
    kind: str
    method: str
    reason: str
    has_tables: bool = False
    columns: int = 1
    render_first: bool = False  # graphics pages: render to an image before OCR


@dataclass
class ConversionPlan:
    path: str
    mode: str
    pages: list[PagePlan] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def ocr_pages(self) -> int:
        return sum(p.method in ENGINE_OF for p in self.pages)

    @property
    def estimated_seconds(self) -> float:
        return sum(SECONDS[p.method] for p in self.pages)

    def methods(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for p in self.pages:
            counts[p.method] = counts.get(p.method, 0) + 1
        return counts

    def to_dict(self) -> dict:
        return {"path": self.path, "mode": self.mode, "error": self.error,
                "warnings": self.warnings, "ocr_pages": self.ocr_pages,
                "estimated_seconds": round(self.estimated_seconds),
                "methods": self.methods(), "pages": [asdict(p) for p in self.pages]}


def detect_engines(settings: Settings) -> Engines:
    """Which OCR engines this machine can run right now."""
    surya_installed = importlib.util.find_spec("surya") is not None
    surya_server = bool(settings.surya_url) or find_llama_server() is not None
    return Engines(
        tesseract=find_tesseract(settings.tesseract_cmd) is not None,
        surya=surya_installed and surya_server,
        gemini=settings.high_accuracy_available,
    )


def _needs_ocr(page: PageInfo) -> bool:
    return page.kind in (SCANNED, GRAPHICS)


def _preferred_ocr(mode: str, ocr_pages: int) -> str:
    if mode == HIGH:
        return OCR_GEMINI
    if mode == FAST:
        return OCR_TESSERACT
    if mode == BEST:
        return OCR_SURYA
    return OCR_SURYA if ocr_pages <= AUTO_SURYA_MAX_PAGES else OCR_TESSERACT


FALLBACK = {OCR_GEMINI: OCR_SURYA, OCR_SURYA: OCR_TESSERACT, OCR_TESSERACT: None}


def _available(method: str, engines: Engines) -> tuple[str | None, list[str]]:
    """Walk the fallback chain until an available engine is found."""
    skipped: list[str] = []
    current: str | None = method
    while current and not engines.has(current):
        skipped.append(ENGINE_OF[current])
        current = FALLBACK[current]
    return current, skipped


def plan_document(info: DocumentInfo, mode: str = AUTO, engines: Engines | None = None,
                  max_pages: int | None = None) -> ConversionPlan:
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}; use one of {', '.join(MODES)}")
    engines = engines or Engines()
    plan = ConversionPlan(path=info.path, mode=mode)
    if info.error:
        plan.error = info.error
        return plan

    pages = info.pages
    if max_pages is not None and len(pages) > max_pages:
        plan.warnings.append(f"only the first {max_pages} of {len(pages)} pages will be converted")
        pages = pages[:max_pages]

    ocr_count = sum(_needs_ocr(p) for p in pages)
    wanted = _preferred_ocr(mode, ocr_count)
    ocr_method, skipped = _available(wanted, engines)

    # Gemini quota: pages beyond today's free quota go to the next engine.
    gemini_budget = engines.gemini_pages_left if ocr_method == OCR_GEMINI else None

    if ocr_count:
        if skipped:
            plan.warnings.append(f"{', '.join(skipped)} not available: using "
                                 f"{ENGINE_OF[ocr_method] if ocr_method else 'nothing'} instead")
        if ocr_method is None:
            plan.warnings.append(f"{ocr_count} scanned page(s) cannot be read: no OCR engine "
                                 "is available, so they will be kept as images")

    for page in pages:
        plan.pages.append(_plan_page(page, ocr_method, gemini_budget, engines))
        if plan.pages[-1].method == OCR_GEMINI and gemini_budget is not None:
            gemini_budget -= 1

    over = sum(1 for p in plan.pages if p.reason.startswith("Gemini quota"))
    if over:
        plan.warnings.append(f"Gemini free quota covers only part of the document: {over} page(s) "
                             "use the free local engine instead")
    hidden = sum(1 for p in pages if p.hidden_text)
    if hidden:
        plan.warnings.append(f"{hidden} scanned page(s) carry a hidden text layer; it is ignored "
                             "and the page is read with OCR")
    return plan


def _plan_page(page: PageInfo, ocr_method: str | None, gemini_budget: int | None,
               engines: Engines) -> PagePlan:
    common = {"number": page.number, "kind": page.kind, "has_tables": bool(page.tables),
              "columns": page.columns}
    if page.kind == UNICODE:
        return PagePlan(method=TEXT, reason="typed Unicode text", **common)
    if page.kind == BIJOY:
        return PagePlan(method=TEXT_BIJOY, reason="legacy Bijoy font text", **common)
    if page.kind == LATIN:
        return PagePlan(method=TEXT, reason="typed English text", **common)
    if page.kind == EMPTY:
        return PagePlan(method=BLANK, reason="no content", **common)

    render = page.kind == GRAPHICS
    why = "text drawn as shapes" if render else "scanned image"
    if ocr_method is None:
        return PagePlan(method=BLANK, reason=f"{why}; no OCR engine: kept as image",
                        render_first=True, **common)
    if ocr_method == OCR_GEMINI and gemini_budget is not None and gemini_budget <= 0:
        fallback, _ = _available(OCR_SURYA, engines)
        return PagePlan(method=fallback or BLANK, reason=f"Gemini quota used up; {why}",
                        render_first=render, **common)
    return PagePlan(method=ocr_method, reason=why, render_first=render, **common)


def format_plan(plan: ConversionPlan) -> str:
    from .analyze import compress_ranges
    name = plan.path.replace("\\", "/").rsplit("/", 1)[-1]
    if plan.error:
        return f"{name}\n  ERROR: {plan.error}"
    lines = [f"{name}  mode={plan.mode}  pages={len(plan.pages)}  OCR pages={plan.ocr_pages}"
             f"  estimate={_human(plan.estimated_seconds)}"]
    for method in sorted(plan.methods(), key=lambda m: -plan.methods()[m]):
        nums = [p.number for p in plan.pages if p.method == method]
        lines.append(f"  {method:<14} pages {compress_ranges(nums)}")
    tables = [p.number for p in plan.pages if p.has_tables]
    if tables:
        lines.append(f"  tables on pages {compress_ranges(tables)}")
    multi = [p.number for p in plan.pages if p.columns > 1]
    if multi:
        lines.append(f"  multi-column pages {compress_ranges(multi)}")
    lines.extend(f"  ! {w}" for w in plan.warnings)
    return "\n".join(lines)


def _human(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.0f} s"
    if seconds < 3600:
        return f"{seconds / 60:.0f} min"
    return f"{seconds / 3600:.1f} h"
