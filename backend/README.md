# bndocx (backend)

Python engine and (from Day 13) API for converting PDF to DOCX with correct Bangla + English text.

## Setup (Windows PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy .env.example .env   # optional: add GEMINI_API_KEY for High accuracy mode
```

## Commands

```powershell
.\.venv\Scripts\bndocx.exe doctor            # check this machine
.\.venv\Scripts\bndocx.exe doctor --online   # also test the Gemini key (no generation quota used)
.\.venv\Scripts\bndocx.exe analyze ..\samples\real --pages   # page type of each PDF page
.\.venv\Scripts\python.exe scripts\make_samples.py   # regenerate samples/generated
.\.venv\Scripts\python.exe -m pytest         # run tests
.\.venv\Scripts\python.exe -m ruff check .   # lint
```

## Layout

```
src/bndocx/
  config.py   settings from env / .env (key never printed)
  doctor.py   environment checks
  analyze.py  page type detection (unicode / bijoy / latin / scanned / graphics / empty)
  cli.py      `bndocx` command
tests/        pytest tests
scripts/      make_samples.py: test PDFs with known correct text
```
