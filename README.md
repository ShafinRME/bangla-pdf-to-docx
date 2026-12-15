# PDF → DOCX Converter (Bangla + English)

A free website and installable web app (PWA) that turns any PDF (typed Unicode Bangla, legacy Bijoy/SutonnyMJ, or scanned) into a properly formatted, editable `.docx`, with no broken Bangla or English fonts.

- 📄 **Plan and 30-day timeline:** [docs/Project-Timeline.pdf](docs/Project-Timeline.pdf) (source: [docs/timeline.html](docs/timeline.html))
- 🧭 **Status:** Day 2 done (16 sample PDFs, `bndocx analyze` page-type detector: [report](docs/day2-sample-report.md)). Next: **Day 3**: OCR engine benchmark.
- 🛠️ Backend setup and commands: [backend/README.md](backend/README.md) · Rules: [docs/coding-rules.md](docs/coding-rules.md)

## Stack (all free)

| Part | Tech | Hosting |
|---|---|---|
| Conversion engine | Python, PyMuPDF, pdf2docx, python-docx, OpenCV | n/a |
| OCR (default) | Tesseract + Surya, free and unlimited, runs on our server | Inside the backend |
| OCR (optional "High accuracy") | Google Gemini API free tier (~20 pages/day on Flash) | Google AI Studio |
| Backend API | FastAPI in Docker | Hugging Face Spaces |
| Website + app | Next.js, Tailwind, PWA | Cloudflare Pages |
| CI | GitHub Actions | GitHub |

## Before Day 1: what you need to do

Do steps 1, 2 and 4, then say **"Start Day 1"** in the chat.

### 1. GitHub repository
1. Sign in at https://github.com (create a free account if needed).
2. Top-right **+** → **New repository**.
3. Name: `bangla-pdf-to-docx` (or any name). Visibility: **Public** (recommended, see the licence note in the plan, section 6).
4. **Do not** tick "Add a README", ".gitignore" or "license"; the repo must be empty.
5. Click **Create repository** and send me the URL (for example `https://github.com/<you>/bangla-pdf-to-docx`).
6. Make sure you can push from this PC: run `git push` once when I ask, and sign in through the browser window Git opens.

### 2. Hugging Face account (backend hosting)
1. Sign up at https://huggingface.co/join (free, no card).
2. Verify your email. Nothing else yet; we create the Space on Day 14.

### 3. Google AI Studio API key (optional, needed by Day 11)
Only for the optional "High accuracy" mode. The app works fully without it. Don't turn on billing, so it can never charge you.

1. Go to https://aistudio.google.com and sign in with a Google account.
2. Click **Get API key** → **Create API key**.
3. **Do not paste the key in the chat.** Instead, create the file `backend/.env` in this folder with one line:
   ```
   GEMINI_API_KEY=your-key-here
   ```
   This file is git-ignored, so it is never uploaded.

### 4. Cloudflare account (website hosting)
1. Sign up at https://dash.cloudflare.com/sign-up (free).
2. Verify your email. We connect it to GitHub on Day 20.

### Day 2 preparation
Put 10–20 real PDFs you care about in `samples/real/` (exam papers, office letters, books, scanned pages, tables). This folder is **git-ignored**, so your documents stay on your PC and are never pushed to GitHub.

## Repository layout

```
docs/       plan, timeline, decision records
backend/    Python engine (bndocx) + API  (Day 1+)
frontend/   Next.js website / PWA         (Day 16+)
samples/    test PDFs (real/ is private)  (Day 2)
```
