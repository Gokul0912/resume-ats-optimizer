from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.core.config import get_settings
from backend.app.routers import (
    analytics,
    applications,
    ats,
    cover_letter,
    export,
    follow_ups,
    guardrail,
    interview_prep,
    jd,
    llm,
    master_bank,
    match,
    profile,
    resume,
    rewrite,
    score,
    tailor,
)


settings = get_settings()

app = FastAPI(title=settings.app_name, version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(resume.router, prefix="/api/resume", tags=["resume"])
app.include_router(analytics.router, prefix="/api/analytics", tags=["analytics"])
app.include_router(applications.router, prefix="/api/applications", tags=["applications"])
app.include_router(follow_ups.router, prefix="/api/follow-ups", tags=["follow-ups"])
app.include_router(interview_prep.router, prefix="/api/interview-prep", tags=["interview-prep"])
app.include_router(profile.router, prefix="/api/profile", tags=["profile"])
app.include_router(jd.router, prefix="/api/jd", tags=["job-description"])
app.include_router(match.router, prefix="/api/match", tags=["match"])
app.include_router(ats.router, prefix="/api/ats", tags=["ats"])
app.include_router(score.router, prefix="/api/score", tags=["score"])
app.include_router(llm.router, prefix="/api/llm", tags=["llm"])
app.include_router(master_bank.router, prefix="/api/master-bank", tags=["master-bank"])
app.include_router(rewrite.router, prefix="/api/rewrite", tags=["rewrite"])
app.include_router(guardrail.router, prefix="/api/guardrail", tags=["guardrail"])
app.include_router(export.router, prefix="/api/export", tags=["export"])
app.include_router(tailor.router, prefix="/api/tailor", tags=["tailor"])
app.include_router(cover_letter.router, prefix="/api/cover-letter", tags=["cover-letter"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
