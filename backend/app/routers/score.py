from fastapi import APIRouter

from backend.app.models.schemas import ScoreRequest, ScoreResult
from backend.app.services.scorer import Scorer


router = APIRouter()
scorer = Scorer()


@router.post("/calculate", response_model=ScoreResult)
def calculate_score(payload: ScoreRequest) -> ScoreResult:
    return scorer.score(payload.resume, payload.match_result, payload.ats_result)
