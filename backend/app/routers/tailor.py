from fastapi import APIRouter

from backend.app.models.schemas import TailorRequest, TailorResult
from backend.app.services.tailor import ResumeTailor


router = APIRouter()
tailor_service = ResumeTailor()


@router.post("/run", response_model=TailorResult)
def tailor_resume(payload: TailorRequest) -> TailorResult:
    return tailor_service.tailor(payload.resume, payload.job_description)
