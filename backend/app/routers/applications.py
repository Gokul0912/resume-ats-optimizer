from fastapi import APIRouter, HTTPException, Response, status

from backend.app.core.config import get_settings
from backend.app.models.schemas import (
    ApplicationCreateRequest,
    ApplicationListResult,
    ApplicationRecord,
    ApplicationTrackerSummary,
    ApplicationUpdateRequest,
)
from backend.app.services.application_tracker import (
    ApplicationNotFoundError,
    ApplicationTrackerStore,
)


router = APIRouter()
store = ApplicationTrackerStore(get_settings().application_tracker_db_path)


@router.get("", response_model=ApplicationListResult)
def list_applications() -> ApplicationListResult:
    return ApplicationListResult(applications=store.list())


@router.post("", response_model=ApplicationRecord, status_code=status.HTTP_201_CREATED)
def create_application(payload: ApplicationCreateRequest) -> ApplicationRecord:
    return store.create(payload)


@router.get("/summary", response_model=ApplicationTrackerSummary)
def get_application_summary() -> ApplicationTrackerSummary:
    return store.summary()


@router.get("/{application_id}", response_model=ApplicationRecord)
def get_application(application_id: int) -> ApplicationRecord:
    try:
        return store.get(application_id)
    except ApplicationNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Application not found.") from exc


@router.patch("/{application_id}", response_model=ApplicationRecord)
def update_application(
    application_id: int,
    payload: ApplicationUpdateRequest,
) -> ApplicationRecord:
    try:
        return store.update(application_id, payload)
    except ApplicationNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Application not found.") from exc


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(application_id: int) -> Response:
    try:
        store.delete(application_id)
    except ApplicationNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Application not found.") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
