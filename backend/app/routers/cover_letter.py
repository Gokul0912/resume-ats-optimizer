from fastapi import APIRouter

from backend.app.models.schemas import CoverLetterRequest, CoverLetterResult
from backend.app.services.cover_letter import CoverLetterGenerator


router = APIRouter()
generator = CoverLetterGenerator()


@router.post("/build", response_model=CoverLetterResult)
def build_cover_letter(payload: CoverLetterRequest) -> CoverLetterResult:
    return generator.generate(
        resume=payload.resume,
        jd=payload.job_description,
        gap_report=payload.gap_report,
        company_name=payload.company_name,
        role_title=payload.role_title,
    )
