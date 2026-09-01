from fastapi import APIRouter, HTTPException

from backend.app.core.config import get_settings
from backend.app.models.schemas import (
    MasterBankImportRequest,
    MasterBankProjectRequest,
    MasterResumeBank,
    StructuredResume,
)
from backend.app.services.master_bank import MasterBankStore


router = APIRouter()
store = MasterBankStore(get_settings().master_bank_path)


@router.get("", response_model=MasterResumeBank)
def get_master_bank() -> MasterResumeBank:
    try:
        return store.load()
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.put("", response_model=MasterResumeBank)
def save_master_bank(payload: MasterResumeBank) -> MasterResumeBank:
    return store.save(payload)


@router.post("/import-resume", response_model=MasterResumeBank)
def import_resume(payload: MasterBankImportRequest) -> MasterResumeBank:
    return store.import_resume(payload.resume, merge=payload.merge)


@router.post("/projects", response_model=MasterResumeBank)
def add_project(payload: MasterBankProjectRequest) -> MasterResumeBank:
    return store.add_project(payload.project)


@router.delete("/projects/{project_id}", response_model=MasterResumeBank)
def delete_project(project_id: str) -> MasterResumeBank:
    return store.delete_project(project_id)


@router.get("/structured-resume", response_model=StructuredResume)
def get_structured_resume() -> StructuredResume:
    return store.to_structured_resume()
