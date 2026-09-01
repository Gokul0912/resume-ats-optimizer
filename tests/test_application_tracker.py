from datetime import date
from pathlib import Path

import pytest

from backend.app.models.schemas import (
    ApplicationCreateRequest,
    ApplicationStatus,
    ApplicationUpdateRequest,
)
from backend.app.services.application_tracker import (
    ApplicationNotFoundError,
    ApplicationTrackerStore,
)


def test_application_tracker_creates_lists_and_normalizes_keywords(tmp_path: Path) -> None:
    store = ApplicationTrackerStore(tmp_path / "applications.sqlite3")

    created = store.create(
        ApplicationCreateRequest(
            company="  Acme Labs  ",
            role=" AI Platform Engineer ",
            status=ApplicationStatus.applied,
            date_applied=date(2026, 9, 1),
            follow_up_date=date(2026, 9, 8),
            keyword_score=84.4,
            matched_keywords=["Python", "python", "RAG"],
            missing_keywords=["Kubernetes"],
            next_action="Follow up with recruiter",
        )
    )

    applications = store.list()

    assert created.id == applications[0].id
    assert applications[0].company == "Acme Labs"
    assert applications[0].role == "AI Platform Engineer"
    assert applications[0].matched_keywords == ["Python", "RAG"]
    assert applications[0].missing_keywords == ["Kubernetes"]


def test_application_tracker_updates_and_deletes_record(tmp_path: Path) -> None:
    store = ApplicationTrackerStore(tmp_path / "applications.sqlite3")
    created = store.create(ApplicationCreateRequest(company="Acme", role="Engineer"))

    updated = store.update(
        created.id,
        ApplicationUpdateRequest(status=ApplicationStatus.phone_screen, notes="Recruiter call."),
    )

    assert updated.status == ApplicationStatus.phone_screen
    assert updated.notes == "Recruiter call."

    store.delete(created.id)
    with pytest.raises(ApplicationNotFoundError):
        store.get(created.id)


def test_application_tracker_summary_reports_funnel_and_due_followups(tmp_path: Path) -> None:
    store = ApplicationTrackerStore(tmp_path / "applications.sqlite3")
    store.create(
        ApplicationCreateRequest(
            company="Acme",
            role="Engineer",
            status=ApplicationStatus.applied,
            date_applied=date(2026, 8, 25),
            follow_up_date=date(2026, 9, 1),
        )
    )
    store.create(
        ApplicationCreateRequest(
            company="Beta",
            role="Developer",
            status=ApplicationStatus.interview,
            date_applied=date(2026, 8, 20),
            follow_up_date=date(2026, 8, 27),
        )
    )

    summary = store.summary(today=date(2026, 9, 1))

    assert summary.total == 2
    assert summary.by_status["applied"] == 1
    assert summary.by_status["interview"] == 1
    assert summary.response_rate == 0.5
    assert summary.interview_conversion_rate == 0.5
    assert [item.company for item in summary.due_follow_ups] == ["Acme"]
