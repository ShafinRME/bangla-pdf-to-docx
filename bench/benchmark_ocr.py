"""Day 3: OCR engine benchmark for Bangla + English pages.

Runs every engine on the same page images and scores them against known-correct text.

Test pages with ground truth (samples/generated):
  mixed_300dpi      clean scan of unicode_mixed.pdf
  mixed_noisy       grey, rotated, speckled, blurred scan (scanned_noisy.pdf)
  mixed_150dpi      low-resolution scan
  conjuncts_300dpi  hard conjuncts and vowel signs
Real pages without ground truth (outputs saved for manual review):
  real_barnabodh, real_charter, real_guideline

Usage (from the repo root, with the bench venv):
  bench\\.venv\\Scripts\\python.exe bench\\benchmark_ocr.py                 # local engines
  bench\\.venv\\Scripts\\python.exe bench\\benchmark_ocr.py --gemini        # + Gemini (uses quota)
  bench\\.venv\\Scripts\\python.exe bench\\benchmark_ocr.py --engines tess_best surya
Results: bench/out/results.json, bench/out/<engine>/<page>.txt, printed table.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

import pymupdf
from PIL import Image
from rapidfuzz.distance import Levenshtein

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "samples" / "generated"
REAL = ROOT / "samples" / "real"
OUT = ROOT / "bench" / "out"
TESS = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
TESS_BEST = ROOT / "bench" / "tessdata_best"

sys.path.insert(0, str(ROOT / "backend" / "src"))


# ---------------------------------------------------------------- pages

def render(pdf: Path, page: int, dpi: int) -> Image.Image:
    with pymupdf.open(pdf) as doc:
        pix = doc[page].get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def test_pages() -> list[dict]:
    mixed = (GEN / "unicode_mixed.txt").read_text(encoding="utf-8")
    conj = (GEN / "unicode_conjuncts.txt").read_text(encoding="utf-8")
    pages = [
        {"id": "mixed_300dpi", "img": lambda: render(GEN / "scanned_clean.pdf", 0, 300), "truth": mixed},
        {"id": "mixed_noisy", "img": lambda: render(GEN / "scanned_noisy.pdf", 0, 300), "truth": mixed},
        {"id": "mixed_150dpi", "img": lambda: render(GEN / "unicode_mixed.pdf", 0, 150), "truth": mixed},
        {"id": "conjuncts_300dpi", "img": lambda: render(GEN / "unicode_conjuncts.pdf", 0, 300),
         "truth": conj},
    ]
    real = [("real_barnabodh", "scanned_barnabodh_vol2.pdf", 9),
            ("real_charter", "tables_bbs_citizen_charter.pdf", 0),
            ("real_guideline", "mixed_nctb_question_guideline.pdf", 0)]
    for pid, fn, n in real:
        if (REAL / fn).is_file():
            pages.append({"id": pid, "img": (lambda f=fn, k=n: render(REAL / f, k, 300)),
                          "truth": None})
    return pages


# ---------------------------------------------------------------- scoring

def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\u200c", "").replace("\u200d", "")  # ZWNJ/ZWJ do not change meaning here
    text = re.sub(r"[•●▪◦|*#`]", " ", text)                 # bullets, table bars, markdown
    return " ".join(text.split())


def only(text: str, bangla: bool) -> str:
    keep = [c for c in text if (("\u0980" <= c <= "\u09ff") if bangla else c.isascii() and c.isalnum())]
    return "".join(keep)


def cer(pred: str, truth: str) -> float:
    if not truth:
        return 0.0
    return Levenshtein.distance(pred, truth) / len(truth)


def score(pred: str, truth: str) -> dict:
    p, t = normalize(pred), normalize(truth)
    return {
        "cer": round(cer(p, t), 4),
        "cer_bangla": round(cer(only(p, True), only(t, True)), 4),
        "cer_english": round(cer(only(p, False), only(t, False)), 4),
    }


# ---------------------------------------------------------------- engines

def _tesseract(img: Image.Image, lang: str, tessdata: Path | None = None) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "page.png"
        img.save(src)
        cmd = [TESS, str(src), "stdout", "-l", lang, "--psm", "3"]
        if tessdata:
            cmd[1:1] = ["--tessdata-dir", str(tessdata)]
        out = subprocess.run(cmd, capture_output=True, timeout=300)
        return out.stdout.decode("utf-8", errors="replace")


def tess_fast(img):
    return _tesseract(img, "ben+eng")


def tess_best(img):
    return _tesseract(img, "ben+eng", TESS_BEST)


def tess_best_ben(img):
    return _tesseract(img, "ben", TESS_BEST)


def tess_script(img):
    return _tesseract(img, "script/Bengali+eng")


_easy = None


def easyocr_engine(img):
    global _easy
    import easyocr
    import numpy as np
    if _easy is None:
        _easy = easyocr.Reader(["bn", "en"], gpu=False, verbose=False)
    results = _easy.readtext(np.array(img), detail=1, paragraph=False)
    return _lines_from_boxes([(r[0], r[1]) for r in results])


def _lines_from_boxes(items) -> str:
    """Group (polygon, text) boxes into reading-order lines."""
    boxes = []
    for poly, text in items:
        ys = [p[1] for p in poly]
        xs = [p[0] for p in poly]
        boxes.append((min(ys), max(ys), min(xs), text))
    boxes.sort()
    lines, current, bottom = [], [], None
    for top, bot, left, text in boxes:
        if current and top > bottom - (bot - top) * 0.5:
            lines.append(" ".join(t for _, t in sorted(current)))
            current = []
        current.append((left, text))
        bottom = bot if not current[:-1] else max(bottom, bot)
    if current:
        lines.append(" ".join(t for _, t in sorted(current)))
    return "\n".join(lines)


_surya = None
LLAMA_SERVER = ROOT / "bench" / "tools" / "llama" / "llama-server.exe"


def surya_engine(img):
    """Surya >= 0.24: a vision-language model served by llama.cpp on CPU."""
    global _surya
    if _surya is None:
        os.environ.setdefault("LLAMA_CPP_BINARY", str(LLAMA_SERVER))
        os.environ.setdefault("SURYA_GGUF_MODEL_FILE", "surya-2.5-Q8_0.gguf")  # 0.63 GB, faster
        from surya.inference import SuryaInferenceManager
        from surya.recognition import RecognitionPredictor
        _surya = RecognitionPredictor(SuryaInferenceManager(method="llamacpp"))
    page = _surya([img], full_page=True)[0]
    blocks = sorted((b for b in page.blocks if not b.skipped), key=lambda b: b.reading_order)
    return "\n".join(_html_to_text(b.html) for b in blocks)


def _html_to_text(fragment: str) -> str:
    """Surya returns HTML per block: keep table rows as tab-separated lines."""
    import html as htmlmod
    s = re.sub(r"</t[dh]>\s*<t[dh][^>]*>", "\t", fragment)
    s = re.sub(r"<br\s*/?>|</(p|tr|li|h\d|div)>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    return htmlmod.unescape(s).strip()


GEMINI_PROMPT = (
    "Transcribe all text on this page exactly as written, in reading order. Keep Bangla as Unicode "
    "Bangla and English as English. Output plain text only, one line per text line. For tables, "
    "put each row on one line with cells separated by a TAB. No commentary, no markdown."
)


def _gemini(img: Image.Image, model: str) -> str:
    from bndocx.config import load_settings
    key = load_settings().gemini_api_key
    if not key:
        raise RuntimeError("no GEMINI_API_KEY in backend/.env")
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=90)
    body = {"contents": [{"parts": [
        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}},
        {"text": GEMINI_PROMPT}]}],
        "generationConfig": {"temperature": 0}}
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(body).encode(), headers={"x-goog-api-key": key,
                                                  "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code}: {exc.read()[:200].decode(errors='replace')}") from None
    parts = data["candidates"][0]["content"].get("parts", [])
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def gemini_flash(img):
    return _gemini(img, "gemini-flash-latest")


def gemini_flash_lite(img):
    return _gemini(img, "gemini-flash-lite-latest")


LOCAL = {"tess_fast": tess_fast, "tess_best": tess_best, "tess_best_ben": tess_best_ben,
         "tess_script": tess_script,
         "easyocr": easyocr_engine, "surya": surya_engine}
CLOUD = {"gemini_flash": gemini_flash, "gemini_flash_lite": gemini_flash_lite}


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engines", nargs="*", help="subset of engines to run")
    ap.add_argument("--gemini", action="store_true", help="also run Gemini (uses free quota)")
    ap.add_argument("--rerun", action="store_true", help="ignore cached outputs")
    args = ap.parse_args()

    engines = dict(LOCAL)
    if args.gemini:
        engines.update(CLOUD)
    if args.engines:
        engines = {k: v for k, v in {**LOCAL, **CLOUD}.items() if k in args.engines}

    OUT.mkdir(parents=True, exist_ok=True)
    results_file = OUT / "results.json"
    results = json.loads(results_file.read_text(encoding="utf-8")) if results_file.is_file() else {}
    pages = test_pages()
    images = {p["id"]: p["img"]() for p in pages}

    for name, fn in engines.items():
        (OUT / name).mkdir(exist_ok=True)
        for page in pages:
            key = f"{name}/{page['id']}"
            txt = OUT / name / f"{page['id']}.txt"
            done = key in results and not results[key].get("error") and txt.is_file()
            if done and not args.rerun:
                continue
            start = time.perf_counter()
            try:
                text = fn(images[page["id"]])
                error = None
            except Exception as exc:  # keep going: one engine failing must not stop the run
                text, error = "", f"{type(exc).__name__}: {exc}"
            seconds = round(time.perf_counter() - start, 1)
            txt.write_text(text, encoding="utf-8")
            entry = {"seconds": seconds, "error": error}
            if page["truth"] is not None and not error:
                entry |= score(text, page["truth"])
            results[key] = entry
            results_file.write_text(json.dumps(results, indent=2), encoding="utf-8")
            print(f"{key:<36} {seconds:>6}s  " +
                  (error or " ".join(f"{k}={v:.1%}" for k, v in entry.items() if k.startswith("cer"))),
                  flush=True)

    print_table(results)


def print_table(results: dict) -> None:
    gt_pages = ["mixed_300dpi", "mixed_noisy", "mixed_150dpi", "conjuncts_300dpi"]
    names = sorted({k.split("/")[0] for k in results})
    print("\nCharacter error rate (lower is better); time per page")
    print(f"{'engine':<18}" + "".join(f"{p:>18}" for p in gt_pages) + f"{'avg time':>10}")
    for n in names:
        row, times = f"{n:<18}", []
        for p in gt_pages:
            r = results.get(f"{n}/{p}")
            if not r:
                cell = "-"
            elif r.get("error"):
                cell = "ERR"
            else:
                cell = f"{r['cer']:.1%}"
                times.append(r["seconds"])
            row += f"{cell:>18}"
        row += f"{(sum(times) / len(times) if times else 0):>9.1f}s"
        print(row)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    main()
