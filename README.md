# Research Brief Generator (VeritasBrief)

A full-stack market research brief generator built with **FastAPI**, **Pydantic v2**, **Google Gemini (`google-genai`)**, **SQLite**, **React + TypeScript + Tailwind CSS**, and **Playwright** (single-page A4 PDF export).

Every quantitative figure (number, percentage, currency amount, date-bound statistic) in the generated one-page brief is linked to a fetched source and **deterministically verified** against a verbatim quote in the stored evidence text. Unverifiable claims are dropped rather than fabricated.

## Folder Structure

```text
.
├── .env.example
├── README.md
├── sample_output/
│   └── ev_charging_infrastructure_brief.pdf
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── config.py          # Environment settings & Demo mode detection
│   │   ├── database.py        # SQLite evidence store, claim ledger, trace & runs
│   │   ├── export.py          # Single-page A4 PDF (Playwright), Markdown, JSON
│   │   └── main.py            # FastAPI endpoints + SSE event streaming
│   ├── agent/
│   │   └── orchestrator.py    # 7-tool Gemini agent loop (max 10 iterations) & Demo pipeline
│   ├── schemas/
│   │   └── brief.py           # Pydantic v2 Brief schema + strict uncited-number validator
│   ├── tools/
│   │   ├── demo_data.py       # Cached multi-tier sample evidence pages (no API keys required)
│   │   ├── extraction.py      # Structured claim extraction (<=40 word verbatim quotes)
│   │   ├── fetch.py           # Resilient HTTP fetcher + trafilatura/BS4 extraction
│   │   ├── search.py          # Pluggable search (Tavily, Serper, Demo) with backoff
│   │   ├── source_discipline.py # Tiering, recency, hash+similarity dedup, domain cap
│   │   └── verify.py          # Deterministic verify_claim & >10% cross_check conflict detector
│   └── tests/
│       ├── test_brief_validator.py
│       ├── test_error_paths_and_e2e.py
│       ├── test_source_discipline.py
│       └── test_verify_and_cross_check.py
└── frontend/
    ├── package.json
    └── src/
        ├── App.tsx
        ├── api.ts
        ├── types.ts
        └── components/
            ├── BriefDocument.tsx
            ├── CitationBadge.tsx
            ├── FactCheckPanel.tsx
            ├── HistoryView.tsx
            └── TimelinePanel.tsx
```

## Setup & Running Locally

### 1. Environment Configuration
Copy `.env.example` to `.env` in the project root:
```bash
cp .env.example .env
```
- **Demo Mode (Zero API Keys Required):** Leave `DEMO_MODE=false` with placeholder keys or set `DEMO_MODE=true`. The app automatically activates Demo Mode using cached multi-tier evidence pages when `GEMINI_API_KEY` is unset.
- **Live Mode:** Set `GEMINI_API_KEY`, `GEMINI_MODEL` (default `gemini-3.5-flash-lite`), and either `TAVILY_API_KEY` (`SEARCH_PROVIDER=tavily`) or `SERPER_API_KEY` (`SEARCH_PROVIDER=serper`).

### 2. Backend (FastAPI)
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
playwright install chromium
cd ..
uvicorn backend.app.main:app --reload --port 8000
```

### 3. Frontend (React + Vite + Tailwind CSS)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## Running Tests

From the project root:
```bash
backend\.venv\Scripts\pytest.exe -v backend\tests
```
Covers:
- `verify_claim` deterministic checks (exact match, normalized whitespace, number/unit/period mismatch, altered quote, Tier 3 exclusion, secondary entailment rejection)
- `cross_check` >10% conflict detection & retention of both sources
- Pydantic `Brief` validator rejecting uncited numbers and unbacked claims
- Source discipline rules (tiering, >24m/5y recency, hash+similarity dedup, 40% domain cap)
- Error paths (vague topics, search backoff & Demo fallback, 403/404/non-HTML/timeout fetch skipping, LLM compose retry loop)
- End-to-end tampering test (editing a quote in SQLite causes `verify_claim` to fail and removes the figure from the recomposed brief) & single-page A4 PDF check.

## API Endpoints
- `POST /api/briefs` — Start a research run (`{topic, region?, time_range?, max_sources?, demo_mode?}`)
- `GET /api/briefs/{id}/stream` — Server-Sent Events (SSE) stream of live tool-call trace events
- `GET /api/briefs/{id}` — Full Brief + trace + evidence pages + claims
- `GET /api/briefs` — Run history
- `GET /api/briefs/{id}/claims` — Claim verification ledger with verbatim evidence excerpts
- `GET /api/briefs/{id}/export?format=pdf|md|json` — Export single-page A4 PDF, Markdown, or JSON
- `POST /api/briefs/{id}/reverify` — Re-run deterministic verification against stored ledger
- `GET /api/health` — Configuration and mode status

## Protecting API Keys Before Publishing on GitHub

1. **`.gitignore` is pre-configured** to exclude `.env`, `.env.*` (except `.env.example`), `*.db` SQLite databases, `*.log`, `backend/.venv/`, `frontend/node_modules/`, and `frontend/dist/`.
2. **Keep real keys only in `.env`** (which stays local on your machine) and keep `.env.example` strictly with placeholders (`your_gemini_api_key_here`, `your_tavily_api_key_here`).
3. **Never expose keys in `frontend/`**: All LLM and search API calls happen exclusively on the FastAPI backend; the React frontend only communicates with `/api/*` endpoints.
4. **Verify before pushing**:
   ```bash
   git status
   ```
   Confirm `.env`, `research_brief.db`, and `debug.log` do **not** appear in `git status`.
5. **If deploying publicly (e.g. Render, Railway, Fly.io)**: Set `GEMINI_API_KEY` and `TAVILY_API_KEY` / `SERPER_API_KEY` in your hosting provider's encrypted **Environment Variables / Secrets** panel—never commit them to the repository.
6. **Rotate keys if ever exposed**: If an API key is ever accidentally pushed to GitHub or shared, immediately revoke and regenerate it in Google AI Studio / Tavily / Serper.
