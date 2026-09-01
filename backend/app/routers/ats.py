from fastapi import APIRouter

from backend.app.models.schemas import AtsCheckRequest, AtsCheckResult
from backend.app.services.ats_rules import AtsRulesEngine


router = APIRouter()
engine = AtsRulesEngine()


@router.post("/check", response_model=AtsCheckResult)
def check_ats(payload: AtsCheckRequest) -> AtsCheckResult:
    return engine.check(
        raw_text=payload.raw_text,
        resume=payload.resume,
        parser_warnings=payload.parser_warnings,
        filename=payload.filename,
    )
