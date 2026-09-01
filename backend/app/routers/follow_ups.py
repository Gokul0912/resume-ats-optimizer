from datetime import date, timedelta

from fastapi import APIRouter, HTTPException

from backend.app.core.config import get_settings
from backend.app.models.schemas import (
    ApplicationUpdateRequest,
    FollowUpCompleteRequest,
    FollowUpDraftRequest,
    FollowUpDraftResult,
    FollowUpReminder,
)
from backend.app.services.application_tracker import (
    ApplicationNotFoundError,
    ApplicationTrackerStore,
)
from backend.app.services.follow_up import FollowUpDraftGenerator


router = APIRouter()
store = ApplicationTrackerStore(get_settings().application_tracker_db_path)
draft_generator = FollowUpDraftGenerator()


@router.get("/due", response_model=list[FollowUpReminder])
def list_due_follow_ups() -> list[FollowUpReminder]:
    return store.due_followups()


@router.post("/{application_id}/draft", response_model=FollowUpDraftResult)
def draft_follow_up(
    application_id: int,
    payload: FollowUpDraftRequest,
) -> FollowUpDraftResult:
    try:
        application = store.get(application_id)
    except ApplicationNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Application not found.") from exc
    return draft_generator.draft(
        application,
        sender_name=payload.sender_name,
        recruiter_name=payload.recruiter_name,
    )


@router.post("/{application_id}/complete", response_model=FollowUpReminder | None)
def complete_follow_up(
    application_id: int,
    payload: FollowUpCompleteRequest,
) -> FollowUpReminder | None:
    next_date = payload.next_follow_up_date or date.today() + timedelta(days=7)
    note = payload.note or f"Followed up. Next check: {next_date.isoformat()}."
    try:
        updated = store.update(
            application_id,
            ApplicationUpdateRequest(follow_up_date=next_date, next_action=note),
        )
    except ApplicationNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Application not found.") from exc

    reminders = [
        reminder for reminder in store.due_followups() if reminder.application.id == updated.id
    ]
    return reminders[0] if reminders else None
