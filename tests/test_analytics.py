from datetime import date
from pathlib import Path

from backend.app.models.schemas import ApplicationCreateRequest, ApplicationStatus, StructuredResume
from backend.app.services.analytics import JobSearchAnalytics
from backend.app.services.application_tracker import ApplicationTrackerStore


def test_multi_jd_gap_analysis_prioritizes_recurring_missing_terms() -> None:
    analytics = JobSearchAnalytics()
    resume = StructuredResume(skills=["Python"])
    descriptions = [
        """
        Company: Acme
        Senior Platform Engineer
        Required skills include Python, Kubernetes, Docker, AWS, and ownership.
        Build reliable deployment systems and optimize cloud infrastructure.
        """,
        """
        Company: Beta
        Backend Engineer
        We need Python, Kubernetes, Docker, Redis, and REST API experience.
        Design and maintain scalable backend services.
        """,
    ]

    result = analytics.analyze_multi_jd_gaps(descriptions, resume=resume)

    assert result.analyzed_count == 2
    gap_by_term = {gap.term: gap for gap in result.recurring_gaps}
    assert gap_by_term["Kubernetes"].missing_count + gap_by_term["Kubernetes"].partial_count == 2
    assert gap_by_term["Docker"].missing_count + gap_by_term["Docker"].partial_count == 2
    assert result.recommendations


def test_weekly_dashboard_reports_current_week_funnel_health(tmp_path: Path) -> None:
    store = ApplicationTrackerStore(tmp_path / "applications.sqlite3")
    for index in range(6):
        store.create(
            ApplicationCreateRequest(
                company=f"Company {index}",
                role="Software Engineer",
                status=ApplicationStatus.applied,
                date_applied=date(2026, 8, 30),
            )
        )
    store.create(
        ApplicationCreateRequest(
            company="Older",
            role="Engineer",
            status=ApplicationStatus.interview,
            date_applied=date(2026, 8, 1),
        )
    )

    dashboard = JobSearchAnalytics(tracker=store).weekly_dashboard(today=date(2026, 9, 1))

    assert dashboard.period_start == date(2026, 8, 26)
    assert dashboard.period_end == date(2026, 9, 1)
    assert dashboard.applications_sent == 6
    assert dashboard.status_counts["applied"] == 6
    assert dashboard.response_rate == 0
    assert any("Response rate is weak" in item for item in dashboard.diagnosis)
