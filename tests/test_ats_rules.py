from backend.app.models.schemas import ContactInfo, ParseWarning, StructuredResume
from backend.app.services.ats_rules import AtsRulesEngine


def test_ats_rules_pass_clean_resume_shape() -> None:
    raw_text = """
    Jane Doe
    jane@example.com | +1 555 123 4567

    Summary
    Backend engineer.

    Skills
    Python, FastAPI, PostgreSQL

    Experience
    Backend Engineer | Acme | Jan 2021 - Present
    Built reliable APIs for internal users.

    Education
    State University | 2018
    """ + " Delivered production software." * 40
    resume = StructuredResume(
        contact=ContactInfo(email="jane@example.com", phone="+1 555 123 4567"),
        summary="Backend engineer.",
        skills=["Python"],
    )

    result = AtsRulesEngine().check(raw_text=raw_text, resume=resume, filename="resume.docx")

    assert result.failed_count == 0
    assert result.format_compliance_score > 0.7


def test_ats_rules_flags_scanned_or_image_resume() -> None:
    result = AtsRulesEngine().check(
        raw_text="",
        parser_warnings=[
            ParseWarning(code="scanned_pdf", message="No selectable text was found."),
        ],
        filename="resume.pdf",
    )

    failed_codes = {check.code for check in result.checks if check.status == "failed"}
    assert "selectable_text" in failed_codes
    assert "image_text" in failed_codes
