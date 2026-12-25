# Resume ATS Optimizer

A self-hosted tool for tailoring a resume to a job description, checking it against ATS rules, and tracking applications. It runs locally, and resume data stays on your machine unless you turn on a remote LLM.

## Features

**Resume and job analysis**
- Parses resumes from text, PDF and DOCX, with warnings when something can't be read cleanly
- Parses job descriptions, weights keywords and separates required from nice-to-have skills
- Matches resume to job by exact keyword coverage and embeddings, with alias normalization (e.g. "JS" and "JavaScript") and a gap report
- ATS format checks with clear pass / warning / fail results, and a weighted score with recommendations

**Rewriting**
- Rewrite suggestions grounded in your own resume, shown as before/after diffs you approve
- A guardrail that flags any new skill, number or claim that isn't backed by your resume
- DOCX and PDF export, with a final ATS check on the exported file

**Job search tools**
- A master resume bank of tagged bullets, metrics and projects to reuse across applications
- Application tracker (SQLite) with a status pipeline, follow-up dates and notes
- Automatic follow-up reminders after 8 days without a response, with draft emails
- Interview prep: questions mapped to the job description, STAR answer outlines and evidence gaps
- LinkedIn profile suggestions and outreach drafts that don't invent referrals
- A weekly dashboard: applications sent, response rate, interview conversion, days to response

**LLM use is optional.** Parsing, keyword extraction and scoring are deterministic. Rewriting can use a local Ollama model or a remote provider, and remote calls only happen if you enable them.

## Stack

Python, FastAPI, Pydantic, SQLite, sentence-transformers (optional), Ollama, Next.js, Docker.

## Layout

```text
backend/app/
  main.py
  models/
  services/
  routers/
frontend/
data/            created on first run (resume bank, tracker database)
tests/
```

## Running it

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
uvicorn backend.app.main:app --reload
```

Or with Docker:

```powershell
docker compose up
```

Copy `.env.example` to `.env` to configure an LLM provider. Requires Python 3.11+.

## License

MIT. See [LICENSE](LICENSE).
