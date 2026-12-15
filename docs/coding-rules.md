# Coding rules

1. **Free tools first.** Every feature must work with no API key. Gemini is optional only.
2. **Secrets never in code or logs.** Keys come from environment variables or `backend/.env` (git-ignored).
3. **User files are private.** Never log file contents; delete uploads after processing.
4. **Unicode everywhere.** Store Bangla as NFC-normalized Unicode; read/write files as UTF-8.
5. **Tests with every change.** `pytest` and `ruff check` must pass before each commit; CI checks it.
6. **One day = one commit set** with a clear message (`Day N: ...`).
