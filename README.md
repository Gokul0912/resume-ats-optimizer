# Resume ATS Optimizer

Self-hosted resume tailoring and ATS analysis tool based on the supplied blueprint.

## Current Implementation

- Pass 0: backend-first project scaffold, typed schemas, API shell, dependency list, test setup.
- Pass 1: deterministic resume parser for text, PDF, and DOCX inputs with parse warnings.
- Pass 2: deterministic job-description parser with keyword weighting and requirement classification.
- Pass 3: local embedding-style matcher with exact keyword coverage and gap reporting.
- Pass 4: ATS format rules engine with transparent pass/warning/fail checks.
- Pass 5: transparent ATS score formula with weighted sub-scores and recommendations.
- Pass 6: LLM client fallback chain with caching, explicit remote opt-in, and local Ollama support.
- Pass 7: grounded rewrite suggestions with reviewable before/after diffs.
- Pass 8: fabrication guardrail that flags unsupported new terms and metrics.
- Pass 9: DOCX/PDF export engine with a final ATS self-check.
- Pass 10: Next.js frontend workflow for parsing, scoring, reviewing, and exporting.
- Pass 11: durable backend master resume bank with tagged bullets, metrics, reusable projects, and API-backed project library.
- Pass 12: upgraded tailoring core with optional remote structured JD extraction, expanded skill taxonomy, alias normalization, stable embeddings, tag-aware matching, and optional local sentence-transformer support.
- Pass 13: SQLite-backed application tracker CRM with status pipeline, keyword scores, follow-up dates, next actions, notes, summary metrics, and frontend tracker workflow.
- Pass 14: follow-up reminder engine with automatic 8-day no-response flags, due follow-up API, grounded email draft generation, next-check scheduling, and tracker UI actions.
- Pass 15: interview prep generator with JD-mapped behavioral and technical questions, STAR answer skeletons, resume-bank evidence grounding, evidence-gap warnings, and frontend prep workflow.
- Pass 16: LinkedIn profile optimizer and networking outreach generator with target-title keyword focus, grounded resume evidence, no-referral fabrication, warnings, and frontend profile workflow.
- Pass 17: multi-JD keyword gap analyzer and weekly job-search dashboard with application volume, response rate, interview conversion, days-to-response, follow-up count, and funnel diagnostics.

The default workflow avoids remote LLM calls. Parsing, keyword extraction, and scoring inputs are deterministic, cheap to test, and safe for private resume data. Remote JD extraction is opt-in from the UI/API and uses the configured LLM provider chain when enabled.

## Layout

```text
backend/
  app/
    main.py
    models/
    services/
    routers/
data/
  master_resume_bank.json  # created locally after first import/save
  application_tracker.sqlite3  # created locally after first tracked application
tests/
requirements.txt
pyproject.toml
docker-compose.yml
```

## Local Setup

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
uvicorn backend.app.main:app --reload
```

If `python` is not on PATH, use the Python executable bundled with Codex or install Python 3.11+.
