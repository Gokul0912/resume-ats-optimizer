from fastapi import APIRouter

from backend.app.core.config import get_settings
from backend.app.models.schemas import (
    LinkedInProfileSuggestion,
    OutreachMessageRequest,
    OutreachMessageResult,
    ProfileOptimizationRequest,
)
from backend.app.services.master_bank import MasterBankStore
from backend.app.services.profile_outreach import ProfileOutreachGenerator


router = APIRouter()
generator = ProfileOutreachGenerator()
bank_store = MasterBankStore(get_settings().master_bank_path)


@router.post("/linkedin", response_model=LinkedInProfileSuggestion)
def optimize_linkedin(payload: ProfileOptimizationRequest) -> LinkedInProfileSuggestion:
    resume = payload.resume or bank_store.to_structured_resume()
    return generator.linkedin_profile(
        resume=resume,
        target_titles=payload.target_titles,
        jd=payload.job_description,
    )


@router.post("/outreach", response_model=OutreachMessageResult)
def generate_outreach(payload: OutreachMessageRequest) -> OutreachMessageResult:
    resume = payload.resume or bank_store.to_structured_resume()
    return generator.outreach_message(
        resume=resume,
        company_name=payload.company_name,
        role_title=payload.role_title,
        jd=payload.job_description,
        recipient_name=payload.recipient_name,
        recipient_role=payload.recipient_role,
        channel=payload.channel,
    )
