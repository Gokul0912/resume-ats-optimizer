from fastapi import APIRouter

from backend.app.core.config import get_settings
from backend.app.models.schemas import (
    MultiJDGapAnalysisRequest,
    MultiJDGapAnalysisResult,
    WeeklyDashboardResult,
)
from backend.app.services.analytics import JobSearchAnalytics
from backend.app.services.application_tracker import ApplicationTrackerStore


router = APIRouter()


def _analytics() -> JobSearchAnalytics:
    settings = get_settings()
    tracker = ApplicationTrackerStore(settings.application_tracker_db_path)
    return JobSearchAnalytics(tracker=tracker)


@router.post("/multi-jd-gaps", response_model=MultiJDGapAnalysisResult)
def analyze_multi_jd_gaps(payload: MultiJDGapAnalysisRequest) -> MultiJDGapAnalysisResult:
    return _analytics().analyze_multi_jd_gaps(
        raw_job_descriptions=payload.raw_job_descriptions,
        resume=payload.resume,
        allow_remote=payload.allow_remote,
    )


@router.get("/weekly-dashboard", response_model=WeeklyDashboardResult)
def weekly_dashboard() -> WeeklyDashboardResult:
    return _analytics().weekly_dashboard()
