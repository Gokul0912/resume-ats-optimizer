from fastapi import APIRouter

from backend.app.models.schemas import RewriteRequest, RewriteResult
from backend.app.services.rewriter import Rewriter


router = APIRouter()
rewriter = Rewriter()


@router.post("/suggest", response_model=RewriteResult)
def suggest_rewrites(payload: RewriteRequest) -> RewriteResult:
    return rewriter.rewrite(
        targets=payload.targets,
        used_verbs=payload.used_verbs,
        allow_remote=payload.allow_remote,
    )
