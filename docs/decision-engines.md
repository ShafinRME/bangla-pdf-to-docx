# Decision: OCR engines (Day 3)

**Date:** 15 December 2026 · **Status:** decided for Tesseract, EasyOCR, Gemini. Surya 0.24 still to measure.

## Question

Which OCR engine reads scanned Bangla + English pages best, for free, on a CPU-only server?

## How we measured

`bench/benchmark_ocr.py` ran every engine on the same pages. **CER** (character error rate) = edits needed to
turn the OCR text into the correct text, divided by the length of the correct text. Lower is better; 1% means
1 wrong character in 100. Correct text comes from `samples/generated/*.txt`. The 3 real pages (old book,
BBS table, NCTB guideline) were checked by eye.

Machine: Intel i5-10310U (4 cores), 16 GB RAM, no GPU. Times are per A4 page.

## Results

| Engine | Clean scan | Noisy scan | 150 DPI | Hard conjuncts | Time / page | Runs where |
|---|---|---|---|---|---|---|
| **Gemini Flash-Lite** (cloud) | **0.7%** | **0.7%** | **0.7%** | 13.7% | **~4 s** | Google, ~500 pages/day free |
| Gemini Flash (cloud) | failed (503) | failed (503) | timeout | **2.2%** | 130 s | Google, ~20 pages/day free |
| **EasyOCR** (bn+en) | 4.3% | 3.9% | 4.7% | 8.9% | 75–210 s | our server |
| Tesseract best (ben+eng) | 14.5% | 17.8% | 4.5% | 27.3% | ~5 s | our server |
| Tesseract fast (ben+eng) | 15.1% | 13.2% | 2.8% | 47.0% | ~4 s | our server |
| Tesseract script/Bengali | 13.0% | 13.2% | 3.0% | 55.4% | ~3 s | our server |
| Surya 0.24 (VLM) | — | — | — | — | — | needs llama.cpp server (pending) |

## What the numbers hide (found by reading the outputs)

1. **Tesseract's big errors are layout, not letters.** At 300 DPI its page-layout step decided the results
   table was a picture and dropped it ("চে জা"); at 150 DPI it kept it, so CER fell to 2.8%. On real tables it
   reads straight across columns and mixes the cells. Its paragraph text is good.
2. **Tesseract puts English junk inside pure Bangla text** ("BOA", "JG", "fags" on the old book page). Using
   Bengali-only (`-l ben`) gives identical output: the Bengali model itself emits Latin letters.
3. **Italic Bangla breaks Tesseract** ("ফন্ট" in italics became "PTAA"); EasyOCR and Gemini read it.
4. **EasyOCR's letters are very good**, conjuncts included, and noise does not hurt it. Its errors are mostly
   dropped punctuation (।, commas), '।' read as '/', 'অ' read as 'স' in old typefaces, and some table digits.
   **But it is slow on CPU**: 1–3 minutes per page here; a free 2-vCPU server will be slower still.
5. **Gemini Flash-Lite keeps tables as rows and columns** and is fast and accurate, **but it can rewrite
   words**: on the BBS page it changed "তথ্যপ্রযুক্তির" to "তথ্যযুক্তির" (Tesseract and EasyOCR were right).
6. **Gemini Flash (non-Lite) is not usable on the free tier**: 5 of 7 pages failed with "model overloaded"
   (HTTP 503) in two attempts 30 minutes apart, and the successful pages took over 2 minutes.

## Decision

| Role | Choice | Why |
|---|---|---|
| **Default OCR (free, unlimited)** | **Tesseract best** run **per block** on our own layout | Fast enough for a free server (~5 s/page). Its letter accuracy is good once we stop its layout step from dropping or mixing tables. |
| **Second pass for weak lines** | **EasyOCR**, only on lines where Tesseract's confidence is low, or for short documents | Much better letters (conjuncts, italics, noise) but too slow for every line of every page. |
| **High accuracy (optional)** | **Gemini Flash-Lite** (`gemini-flash-lite-latest`) | Best overall accuracy and table structure, fast, largest free quota. |
| Not used | Gemini Flash | Overloaded on the free tier. |
| Pending | Surya 0.24 | Must be measured before Day 9 (needs the llama.cpp server). If it beats EasyOCR at similar speed, it replaces EasyOCR as the second pass. |

## Consequences for the plan

- **Day 9** gets its own **layout + table detection** (text blocks, table cells, reading order), and OCR runs
  per block or per cell. This fixes Tesseract's biggest error and also gives the DOCX builder its structure.
- **Day 6 / Day 9 cleanup rules:** remove Latin junk words inside Bangla lines, map '/' or '|' at line end back to
  '।', and restore missing dandas.
- **Gemini guard:** before using a Gemini line, compare it with the local OCR line. If they differ a lot in
  a word that local OCR read with high confidence, keep the local word. This blocks silent rewrites like
  "তথ্যপ্রযুক্তির" → "তথ্যযুক্তির".
- **Settings:** default Gemini model becomes `gemini-flash-lite-latest`.
- **Server speed:** EasyOCR's speed on the free server is a risk; Day 14 will measure it on Hugging Face.

## Reproduce

```powershell
bench\.venv\Scripts\python.exe bench\benchmark_ocr.py                  # local engines
bench\.venv\Scripts\python.exe bench\benchmark_ocr.py --gemini         # + Gemini (uses free quota)
```
Setup: `bench/.venv` with `torch` (CPU), `easyocr`, `surya-ocr`, `rapidfuzz`, `pymupdf`, `pillow`;
Tesseract 5.5 with `ben`, `eng`, `script/Bengali`; best models in `bench/tessdata_best/` from
https://github.com/tesseract-ocr/tessdata_best.
