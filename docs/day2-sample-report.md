# Day 2 report: sample PDFs and page analyzer

`bndocx analyze` checked **16 files / 611 pages** in about 14 seconds.

## Sample files

Real files are public documents (Bangladesh Gazette, NCTB, BBS, Bangla Wikipedia, archive.org public-domain
scans). They stay in `samples/real/` (git-ignored). Generated files are in `samples/generated/` with a `.txt`
file holding the exact correct text, for measuring accuracy on Day 3.

| File | Source | Pages | Type | Pages by type |
|---|---|---|---|---|
| `scanned_clean.pdf` | generated | 1 | **scanned** | scanned 1 |
| `scanned_noisy.pdf` | generated | 1 | **scanned** | scanned 1 |
| `unicode_conjuncts.pdf` | generated | 1 | **unicode** | unicode 1 |
| `unicode_mixed.pdf` | generated | 1 | **unicode** | unicode 1 |
| `bijoy_gazette_42998.pdf` | real | 7 | **bijoy** | bijoy 7 |
| `bijoy_gazette_44059.pdf` | real | 4 | **bijoy** | bijoy 4 |
| `mixed_nctb_question_guideline.pdf` | real | 3 | **scanned** | scanned 3 |
| `scanned_barnabodh_vol2.pdf` | real | 102 | **scanned** | scanned 102 |
| `scanned_kusumabali_vol1.pdf` | real | 158 | **scanned** | scanned 158 |
| `tables_bbs_basic_statistics.pdf` | real | 2 | **mixed** | bijoy 1, graphics 1 |
| `tables_bbs_citizen_charter.pdf` | real | 20 | **scanned** | scanned 20 |
| `tables_nctb_class_routine.pdf` | real | 3 | **bijoy** | bijoy 3 |
| `tables_nctb_lesson_plan_2017.pdf` | real | 188 | **mixed** | bijoy 171, latin 12, empty 5 |
| `unicode_wiki_bangladesh.pdf` | real | 65 | **unicode** | unicode 65 |
| `unicode_wiki_dhaka.pdf` | real | 25 | **unicode** | unicode 25 |
| `unicode_wiki_rabindranath.pdf` | real | 30 | **unicode** | unicode 30 |

**All pages:** scanned 285 (46%), bijoy 186 (30%), unicode 122 (19%), latin 12 (1%), empty 5 (0%), graphics 1 (0%)

## What each type means

| Type | Pipeline |
|---|---|
| unicode | layout + Bangla repair (Days 6-7) |
| bijoy | layout + Bijoy->Unicode (Day 5) |
| latin | layout only |
| scanned | OCR (Day 9) |
| graphics | text drawn as vector shapes: render + OCR |
| empty | blank page |

## Findings

1. **Even clean typed Bangla extracts with errors.** From `unicode_mixed.pdf` (Nirmala UI, made by Edge):
   "ওয়ার্ড" comes out as "ওয়াার্ড" (doubled া), "যুক্তাক্ষর" as "যুক্তাাক্ষর", and words split across lines
   ("উদ্দে / শ্য"). Day 6 (Bangla repair) must fix these; the generated `.txt` files let us measure it.
2. **Government documents are mostly Bijoy (SutonnyMJ, KongshoMJ).** Gazettes, NCTB and BBS files all use
   legacy fonts, so the Day 5 Bijoy->Unicode converter matters a lot.
3. **"Scanned" PDFs often carry a hidden, useless OCR text layer** (e.g. the NCTB question guideline extracts
   as `I$fl~~ fi'i'4...`). The analyzer ignores text on pages fully covered by an image and sends them to OCR.
4. **Some pages draw text as vector shapes** (BBS statistics page 2: ~2,700 paths, no letters). New type
   `graphics`: render the page and OCR it.
5. **Fixed during testing:** `LiberationSans-Italic` was wrongly matched as a legacy "ANSI" font (now
   case-sensitive), Bijoy-text guessing is skipped on pages that already contain Unicode Bangla, and
   reading text without image data made scanned books ~100x faster (110 s -> 14 s for all samples).
