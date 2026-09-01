from fastapi import APIRouter

from backend.app.models.schemas import JDParseRequest, JDParseResult
from backend.app.services.jd_parser import JDParser


router = APIRouter()
parser = JDParser()


@router.post("/parse", response_model=JDParseResult)
def parse_job_description(payload: JDParseRequest) -> JDParseResult:
    return parser.parse(payload.raw_text, allow_remote=payload.allow_remote)
