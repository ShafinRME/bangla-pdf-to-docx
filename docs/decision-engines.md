# Decision: OCR engines (Day 3)

**Date:** 15 December 2026 · **Status:** decided (all engines measured, Surya added later the same day).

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
| **Surya 0.24** (local VLM, llama.cpp) | **0.4%** | **1.1%** | **0.2%** | 15.6% | 110–300 s | our server |
| **Gemini Flash-Lite** (cloud) | 0.7% | **0.7%** | 0.7% | 13.7% | **~4 s** | Google, ~500 pages/day free |
| Gemini Flash (cloud) | failed (503) | failed (503) | timeout | **2.2%** | 130 s | Google, ~20 pages/day free |
| **EasyOCR** (bn+en) | 4.3% | 3.9% | 4.7% | 8.9% | 75–210 s | our server |
| Tesseract best (ben+eng) | 14.5% | 17.8% | 4.5% | 27.3% | ~5 s | our server |
| Tesseract fast (ben+eng) | 15.1% | 13.2% | 2.8% | 47.0% | ~4 s | our server |
| Tesseract script/Bengali | 13.0% | 13.2% | 3.0% | 55.4% | ~3 s | our server |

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
6. **Surya is the best free engine overall.** On the old book it produced near-perfect text (ব্যঞ্জন,
   আশ্রয়, উচ্চারণ, dandas all right) where Tesseract and EasyOCR made many mistakes, and on the BBS page it
   returned the table as real rows and cells and kept "তথ্যপ্রযুক্তির" correct. It returns HTML per block
   (headings, paragraphs, tables), which the DOCX builder can use directly. Its cost is speed: about
   2 minutes per page on this laptop's CPU (5 minutes for a dense old-book page). Its model weights are free
   for organisations under $5M revenue/funding (Datalab OpenRAIL licence); the code is Apache-2.0.
   On Windows its built-in launcher fails (`os.WNOHANG` is Linux-only), so we start `llama-server` ourselves
   and point Surya at it (`SURYA_INFERENCE_URL`); on the Linux server this is not an issue.
7. **Gemini Flash (non-Lite) is not usable on the free tier**: 5 of 7 pages failed with "model overloaded"
   (HTTP 503) in two attempts 30 minutes apart, and the successful pages took over 2 minutes.

## Decision

Users choose a mode; the app suggests one from the number of scanned pages.

| Mode | Engine | When | Speed |
|---|---|---|---|
| **Best (free)** - default for scanned pages | **Surya** | up to ~20 scanned pages (queued, with per-page progress) | ~2-5 min/page |
| **Fast (free)** | **Tesseract best**, run per block on our own layout | long scanned documents, or when the queue is busy | ~5 s/page |
| **High accuracy (cloud, optional)** | **Gemini Flash-Lite** (`gemini-flash-lite-latest`) | user wants speed and quality and agrees to cloud processing | ~4 s/page, ~500 pages/day |

- **EasyOCR is dropped**: Surya is more accurate on every real page at a similar speed, and gives layout too.
- **Gemini Flash is dropped**: overloaded on the free tier.
- Digital pages (Unicode, Bijoy) never need OCR; this only applies to scanned and `graphics` pages.

## Consequences for the plan

- **Day 9** uses Surya's block HTML (headings, paragraphs, tables) as the structure for scanned pages. For Fast
  mode it adds its own **layout + table detection**, and Tesseract runs per block or per cell. This fixes
  Tesseract's biggest error.
- **Day 6 / Day 9 cleanup rules:** remove Latin junk words inside Bangla lines, map '/' or '|' at line end back to
  '।', and restore missing dandas.
- **Gemini guard:** before using a Gemini line, compare it with the local OCR line. If they differ a lot in
  a word that local OCR read with high confidence, keep the local word. This blocks silent rewrites like
  "তথ্যপ্রযুক্তির" → "তথ্যযুক্তির".
- **Settings:** default Gemini model becomes `gemini-flash-lite-latest`.
- **Server speed:** Surya on a free 2-vCPU server may take 5+ minutes per page. Day 14 measures it on Hugging
  Face; Day 24 (large PDFs) adds the job queue. The Docker image must include `llama-server` and the 0.84 GB
  Surya model.

## Reproduce

```powershell
bench\.venv\Scripts\python.exe bench\benchmark_ocr.py                  # local engines
bench\.venv\Scripts\python.exe bench\benchmark_ocr.py --gemini         # + Gemini (uses free quota)
```
Surya on Windows: start the server first, then run with `SURYA_INFERENCE_URL=http://127.0.0.1:8765`:
```powershell
bench\tools\llama\llama-server.exe -m <surya-2.5-Q8_0.gguf> --mmproj <surya-2.5-mmproj.gguf> --host 127.0.0.1 --port 8765 --parallel 1 --ctx-size 16384 --alias datalab-to/surya-ocr-2.5 --jinja --special
```
(llama.cpp CPU build from https://github.com/ggml-org/llama.cpp/releases; models download to the
Hugging Face cache on first use.)
Setup: `bench/.venv` with `torch` (CPU), `easyocr`, `surya-ocr`, `rapidfuzz`, `pymupdf`, `pillow`;
Tesseract 5.5 with `ben`, `eng`, `script/Bengali`; best models in `bench/tessdata_best/` from
https://github.com/tesseract-ocr/tessdata_best.
