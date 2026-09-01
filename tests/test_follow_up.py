from datetime import date
from pathlib import Path

from backend.app.models.schemas import ApplicationCreateRequest, ApplicationStatus
from backend.app.services.application_tracker import ApplicationTrackerStore
from backend.app.services.follow_up import FollowUpDraftGenerator


def test_tracker_auto_flags_applied_application_after_wait_period(tmp_path: Path) -> None:
    store = ApplicationTrackerStore(tmp_path / "applications.sqlite3")
    store.create(
        ApplicationCreateRequest(
            company="Acme",
            role="Backend Engineer",
            status=ApplicationStatus.applied,
            date_applied=date(2026, 8, 20),
        )
    )

    reminders = store.due_followups(today=date(2026, 9, 1), default_wait_days=8)

    assert len(reminders) == 1
    assert reminders[0].due_date == date(2026, 8, 28)
    assert reminders[0].days_since_applied == 12
    assert reminders[0].reason == "No response after 8 days."


def test_tracker_uses_explicit_follow_up_date_for_saved_or_applied_records(tmp_path: Path) -> None:
    store = ApplicationTrackerStore(tmp_path / "applications.sqlite3")
    store.create(
        ApplicationCreateRequest(
            company="Beta",
            role="Frontend Developer",
            status=ApplicationStatus.saved,
            follow_up_date=date(2026, 9, 1),
        )
    )

    reminders = store.due_followups(today=date(2026, 9, 1))

    assert len(reminders) == 1
    assert reminders[0].application.company == "Beta"
    assert reminders[0].reason == "Scheduled follow-up date is due."


def test_follow_up_draft_is_specific_and_grounded(tmp_path: Path) -> None:
    store = ApplicationTrackerStore(tmp_path / "applications.sqlite3")
    application = store.create(
        ApplicationCreateRequest(
            company="Acme AI",
            role="AI Platform Engineer",
            status=ApplicationStatus.applied,
            date_applied=date(2026, 8, 24),
            keyword_score=87.2,
            matched_keywords=["Python", "RAG", "FastAPI"],
        )
    )

    result = FollowUpDraftGenerator().draft(
        application,
        sender_name="Jane Doe",
        recruiter_name="Sam",
        today=date(2026, 9, 1),
    )

    assert result.subject == "Following up on AI Platform Engineer at Acme AI"
    assert "Hi Sam," in result.body
    assert "submitted on 2026-08-24" in result.body
    assert "Python, RAG, and FastAPI" in result.body
    assert "87" in result.body
    assert result.recommended_next_follow_up_date == date(2026, 9, 8)
