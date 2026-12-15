# Sample PDFs

- `real/`: real documents. **Git-ignored**: they stay on your PC and are never pushed.
- `generated/`: test PDFs made by `backend/scripts/make_samples.py`, each with a `.txt` holding the exact
  correct text (ground truth for accuracy tests). Committed.

Analyze them all: `backend\.venv\Scripts\bndocx.exe analyze samples\generated samples\real`
Latest results: [docs/day2-sample-report.md](../docs/day2-sample-report.md)

## Where the files in `real/` came from (all public documents)

| File | Source |
|---|---|
| `bijoy_gazette_44059.pdf` | https://www.dpp.gov.bd/bgpress/bangla/index.php/home/download_file/gazettes/44059_13131.pdf |
| `bijoy_gazette_42998.pdf` | https://www.dpp.gov.bd/bgpress/bangla/index.php/home/download_file/gazettes/42998_53218.pdf |
| `scanned_barnabodh_vol2.pdf` | https://archive.org/download/dli.bengal.10689.3058/10689.3058.pdf |
| `scanned_kusumabali_vol1.pdf` | https://archive.org/download/dli.bengal.10689.8035/10689.8035.pdf |
| `unicode_wiki_bangladesh.pdf` | https://bn.wikipedia.org/api/rest_v1/page/pdf/বাংলাদেশ |
| `unicode_wiki_dhaka.pdf` | https://bn.wikipedia.org/api/rest_v1/page/pdf/ঢাকা |
| `unicode_wiki_rabindranath.pdf` | https://bn.wikipedia.org/api/rest_v1/page/pdf/রবীন্দ্রনাথ_ঠাকুর |
| `tables_nctb_class_routine.pdf` | NCTB publications: https://nctb.gov.bd/pages/publications |
| `tables_nctb_lesson_plan_2017.pdf` | NCTB publications (বার্ষিক পাঠ পরিকল্পনা প্রাথমিক ২০১৭) |
| `mixed_nctb_question_guideline.pdf` | NCTB publications (মনোবিজ্ঞান প্রশ্নপত্র প্রণয়ন নির্দেশনা) |
| `tables_bbs_basic_statistics.pdf` | BBS publications: https://bbs.gov.bd/pages/publications (বাংলাদেশ কিছু মৌলিক পরিসংখ্যান) |
| `tables_bbs_citizen_charter.pdf` | BBS website (সেবা প্রদান প্রতিশ্রুতি) |

Add your own documents to `real/` any time; they are never uploaded.
