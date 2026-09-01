from fastapi import APIRouter, File, Form, UploadFile

from backend.app.models.schemas import ExportRequest, ExportResult, StructuredResume
from backend.app.services.exporter import Exporter


router = APIRouter()
exporter = Exporter()


@router.post("/build", response_model=ExportResult)
def build_export(payload: ExportRequest) -> ExportResult:
    return exporter.export(payload.resume, template_name=payload.template_name)


@router.post("/build-from-template", response_model=ExportResult)
async def build_export_from_template(
    resume_json: str = Form(...),
    file: UploadFile = File(...),
) -> ExportResult:
    content = await file.read()
    resume = StructuredResume.model_validate_json(resume_json)
    return exporter.export_from_template(
        resume=resume,
        template_bytes=content,
        filename=file.filename or "resume.docx",
    )
