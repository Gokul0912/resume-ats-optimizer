from fastapi import APIRouter

from backend.app.core.config import get_settings
from backend.app.models.schemas import InterviewPrepRequest, InterviewPrepResult
from backend.app.services.interview_prep import InterviewPrepGenerator
from backend.app.services.master_bank import MasterBankStore


router = APIRouter()
generator = InterviewPrepGenerator()
bank_store = MasterBankStore(get_settings().master_bank_path)


@router.post("/generate", response_model=InterviewPrepResult)
def generate_interview_prep(payload: InterviewPrepRequest) -> InterviewPrepResult:
    resume = payload.resume or bank_store.to_structured_resume()
    return generator.generate(
        jd=payload.job_description,
        resume=resume,
        max_behavioral=payload.max_behavioral,
        max_technical=payload.max_technical,
    )
