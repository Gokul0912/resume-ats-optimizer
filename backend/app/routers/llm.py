from fastapi import APIRouter, HTTPException

from backend.app.models.schemas import LlmGenerateRequest, LlmGenerateResult
from backend.app.services.llm_client import AllProvidersExhaustedError, LlmClient


router = APIRouter()
client = LlmClient()


@router.post("/generate", response_model=LlmGenerateResult)
def generate(payload: LlmGenerateRequest) -> LlmGenerateResult:
    try:
        return client.generate(
            prompt=payload.prompt,
            schema=payload.output_schema,
            allow_remote=payload.allow_remote,
        )
    except AllProvidersExhaustedError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
