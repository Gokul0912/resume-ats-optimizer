from fastapi import APIRouter

from backend.app.models.schemas import MatchRequest, MatchResult
from backend.app.services.matcher import Matcher


router = APIRouter()
matcher = Matcher()


@router.post("/analyze", response_model=MatchResult)
def analyze_match(payload: MatchRequest) -> MatchResult:
    return matcher.match(payload.resume, payload.job_description)
