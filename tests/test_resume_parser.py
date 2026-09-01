from backend.app.services.resume_parser import ResumeParser


def test_resume_parser_extracts_core_sections_from_text() -> None:
    raw = """
    Jane Doe
    jane@example.com | +1 555 123 4567 | github.com/jane

    Summary
    Backend engineer focused on reliable APIs.

    Technical Skills
    Python, FastAPI, PostgreSQL, Docker

    Professional Experience
    Senior Backend Engineer | Acme Inc | Jan 2021 - Present
    - Built FastAPI services used by 120 internal users.
    - Reduced batch processing time by 35%.

    Education
    State University | B.S. Computer Science | 2018
    """

    result = ResumeParser().parse_text(raw)

    assert result.structured.contact.email == "jane@example.com"
    assert "Python" in result.structured.skills
    assert result.structured.experience[0].company == "Acme Inc"
    assert result.structured.experience[0].bullets[0].has_metric is True
    assert result.parse_confidence >= 0.75


def test_resume_parser_warns_on_low_confidence_text() -> None:
    result = ResumeParser().parse_text("Just a paragraph with no recognizable resume sections.")

    assert result.parse_confidence < 0.55
    assert any(warning.code == "low_parse_confidence" for warning in result.warnings)
