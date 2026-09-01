from fastapi import APIRouter

from backend.app.models.schemas import FabricationCheckRequest, FabricationCheckResult
from backend.app.services.fabrication_guard import FabricationGuard


router = APIRouter()
guard = FabricationGuard()


@router.post("/fabrication-check", response_model=FabricationCheckResult)
def fabrication_check(payload: FabricationCheckRequest) -> FabricationCheckResult:
    return guard.check(
        source_text=payload.source_text,
        rewritten_text=payload.rewritten_text,
        allowed_terms=payload.allowed_terms,
    )
