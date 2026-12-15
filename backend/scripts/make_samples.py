"""Generate test PDFs whose correct text we know exactly (ground truth).

Writes to samples/generated/:
  unicode_mixed.pdf       typed Bangla + English: headings, bold, list, table, Bangla digits
  unicode_conjuncts.pdf   hard conjuncts (যুক্তাক্ষর) and vowel signs
  scanned_clean.pdf       image-only copy of unicode_mixed (300 DPI)
  scanned_noisy.pdf       image-only, slightly rotated, grey, noisy, blurred (like a phone scan)
  *.txt                   the exact text of each document (used to score OCR on Day 3)

Needs Microsoft Edge or Google Chrome (their text shaping renders Bangla correctly)
and the dev extras: pip install -e ".[dev]"
Run:  python scripts/make_samples.py
"""

from __future__ import annotations

import html
import random
import shutil
import subprocess
import tempfile
from pathlib import Path

import pymupdf
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "samples" / "generated"

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "msedge", "google-chrome", "chromium",
]

CSS = """
@page { size: A4; margin: 20mm; }
body { font-family: 'Nirmala UI', 'Noto Sans Bengali', 'Segoe UI', sans-serif;
       font-size: 12pt; line-height: 1.6; color: #000; }
h1 { font-size: 20pt; margin: 0 0 8px; } h2 { font-size: 15pt; margin: 16px 0 6px; }
table { border-collapse: collapse; margin: 8px 0; }
td, th { border: 1px solid #000; padding: 4px 10px; }
"""

# Each document is a list of blocks: (kind, content). The same blocks produce
# the HTML (for the PDF) and the plain ground-truth text, so they always agree.
MIXED = [
    ("h1", "বাংলা ও English মিশ্র নথি"),
    ("p", "এটি একটি পরীক্ষামূলক নথি। This document mixes Bangla and English text "
          "to test the converter."),
    ("h2", "১. উদ্দেশ্য (Purpose)"),
    ("p_rich", [("", "পিডিএফ থেকে "), ("b", "ওয়ার্ড ফাইল"), ("", " তৈরি করার সময় "),
                ("i", "ফন্ট"), ("", " যেন না ভাঙে, সেটি নিশ্চিত করা।")]),
    ("h2", "২. বৈশিষ্ট্য (Features)"),
    ("ul", ["যুক্তাক্ষর সঠিক রাখা: ক্ষ, জ্ঞ, ন্ত্র, স্ক্র",
            "English words stay unchanged: Microsoft Word, Google Docs",
            "বাংলা সংখ্যা: ০১২৩৪৫৬৭৮৯ এবং English digits: 0123456789"]),
    ("h2", "৩. ফলাফল সারণি (Results table)"),
    ("table", [["ক্রমিক", "বিষয়", "Score"],
               ["১", "বাংলা", "৯৫"],
               ["২", "English", "88"],
               ["৩", "গণিত (Math)", "৯০"]]),
    ("p", "তারিখ: ১৫ ডিসেম্বর ২০২৬। স্থান: ঢাকা, বাংলাদেশ।"),
]

CONJUNCTS = [
    ("h1", "যুক্তাক্ষর ও কার-চিহ্ন পরীক্ষা"),
    ("p", "কি কী কু কূ কৃ কে কৈ কো কৌ ক্ক ক্ট ক্ত ক্র ক্ল ক্ষ ক্ষ্ম"),
    ("p", "গ্ধ গ্ন ঙ্ক ঙ্গ চ্চ জ্জ জ্ঞ ঞ্চ ঞ্জ ট্ট ড্ড ণ্ট ণ্ড ত্ত ত্থ ত্র দ্ব দ্ভ ন্ত ন্ত্র ন্দ ন্ধ"),
    ("p", "প্ত প্র ব্দ ব্জ ম্প ম্ব র্ক র্গ র্থ র্ম ল্প শ্চ ষ্ট ষ্ঠ ষ্ণ স্ক স্ক্র স্ত স্থ স্প হ্ন হ্ম"),
    ("p", "শিক্ষা বিজ্ঞান রাষ্ট্র স্বাস্থ্য উজ্জ্বল সন্ধ্যা কৃষ্ণ মুক্তিযুদ্ধ প্রতিষ্ঠান সংস্কৃতি"),
    ("p", "ঋতু ঐক্য ঔষধ ৎ ং ঃ ঁ য় ড় ঢ় — চাঁদ, দুঃখ, বাংলা, উৎসব, আষাঢ়"),
]


def _rich(parts) -> str:
    out = []
    for tag, text in parts:
        t = html.escape(text)
        out.append(f"<{tag}>{t}</{tag}>" if tag else t)
    return "".join(out)


def to_html(blocks, title: str) -> str:
    body = []
    for kind, content in blocks:
        if kind in ("h1", "h2", "p"):
            body.append(f"<{kind}>{html.escape(content)}</{kind}>")
        elif kind == "p_rich":
            body.append(f"<p>{_rich(content)}</p>")
        elif kind == "ul":
            body.append("<ul>" + "".join(f"<li>{html.escape(i)}</li>" for i in content) + "</ul>")
        elif kind == "table":
            head, *rows = content
            th = "".join(f"<th>{html.escape(c)}</th>" for c in head)
            tr = "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>"
                         for r in rows)
            body.append(f"<table><tr>{th}</tr>{tr}</table>")
    return (f'<!DOCTYPE html><html lang="bn"><head><meta charset="utf-8"><title>{title}</title>'
            f"<style>{CSS}</style></head><body>{''.join(body)}</body></html>")


def to_text(blocks) -> str:
    lines = []
    for kind, content in blocks:
        if kind in ("h1", "h2", "p"):
            lines.append(content)
        elif kind == "p_rich":
            lines.append("".join(t for _, t in content))
        elif kind == "ul":
            lines.extend(content)
        elif kind == "table":
            lines.extend("\t".join(r) for r in content)
    return "\n".join(lines) + "\n"


def find_browser() -> str:
    for b in BROWSERS:
        if Path(b).is_file() or shutil.which(b):
            return b
    raise SystemExit("Edge or Chrome is needed to render Bangla correctly.")


def html_to_pdf(html_text: str, pdf: Path, browser: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "page.html"
        src.write_text(html_text, encoding="utf-8")
        subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={pdf}", src.as_uri()],
                       check=True, capture_output=True, timeout=120)
    if not pdf.is_file():
        raise SystemExit(f"Browser did not create {pdf}")


def to_scanned(src: Path, dst: Path, noisy: bool, dpi: int = 300) -> None:
    rng = random.Random(42)  # fixed seed: same output every run
    out = pymupdf.open()
    with pymupdf.open(src) as doc:
        for page in doc:
            pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
            img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
            if noisy:
                img = img.rotate(1.2, resample=Image.BICUBIC, expand=False, fillcolor=255)
                img = img.filter(ImageFilter.GaussianBlur(0.8))
                px = img.load()
                for _ in range(img.width * img.height // 150):  # salt-and-pepper speckles
                    x, y = rng.randrange(img.width), rng.randrange(img.height)
                    px[x, y] = rng.choice((0, 90, 200))
                img = img.point(lambda v: int(40 + v * 0.75))  # grey paper, faded ink
            jpg = Path(tempfile.gettempdir()) / f"bndocx_scan_{page.number}.jpg"
            img.save(jpg, quality=80 if noisy else 92)
            new = out.new_page(width=page.rect.width, height=page.rect.height)
            new.insert_image(new.rect, filename=str(jpg))
            jpg.unlink()
    out.save(dst, garbage=4, deflate=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    browser = find_browser()
    for name, blocks, title in (("unicode_mixed", MIXED, "Mixed"),
                                ("unicode_conjuncts", CONJUNCTS, "Conjuncts")):
        html_to_pdf(to_html(blocks, title), OUT / f"{name}.pdf", browser)
        (OUT / f"{name}.txt").write_text(to_text(blocks), encoding="utf-8")
        print("wrote", name)

    truth = (OUT / "unicode_mixed.txt").read_text(encoding="utf-8")
    for name, noisy in (("scanned_clean", False), ("scanned_noisy", True)):
        to_scanned(OUT / "unicode_mixed.pdf", OUT / f"{name}.pdf", noisy)
        (OUT / f"{name}.txt").write_text(truth, encoding="utf-8")
        print("wrote", name)


if __name__ == "__main__":
    main()
