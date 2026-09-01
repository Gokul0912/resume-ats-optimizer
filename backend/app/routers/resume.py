from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.app.models.schemas import ResumeParseResult
from backend.app.services.resume_parser import ResumeParser, UnsupportedResumeFormatError


router = APIRouter()
parser = ResumeParser()


@router.post("/parse", response_model=ResumeParseResult)
async def parse_resume(file: UploadFile = File(...)) -> ResumeParseResult:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded resume file is empty.")

    try:
        return parser.parse_bytes(content, filename=file.filename or "resume")
    except UnsupportedResumeFormatError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
