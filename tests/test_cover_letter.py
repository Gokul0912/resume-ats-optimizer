from backend.app.models.schemas import (
    ExperienceItem,
    RankedKeyword,
    ResumeBullet,
    StructuredJobDescription,
    StructuredResume,
)
from backend.app.services.cover_letter import CoverLetterGenerator
from backend.app.services.tailor import ResumeTailor


def test_cover_letter_uses_supported_jd_skills_and_excludes_tier_three_gaps() -> None:
    resume = StructuredResume(
        skills=["AI Integration - OpenAI, RAG, MCP, Vector Databases"],
        experience=[
            ExperienceItem(
                bullets=[
                    ResumeBullet(
                        id="b1",
                        text="Designed prompt-based workflows for document drafting.",
                    )
                ]
            )
        ],
    )
    jd = StructuredJobDescription(
        hard_skills=["ChatGPT", "Prompt Engineering", "Bubble.io"],
        responsibilities=["Build AI document workflows with ChatGPT and prompt engineering."],
        keywords_ranked=[
            RankedKeyword(term="ChatGPT", weight=0.9, frequency=1),
            RankedKeyword(term="Prompt Engineering", weight=0.9, frequency=1),
            RankedKeyword(term="Bubble.io", weight=0.9, frequency=1),
        ],
    )

    tailoring = ResumeTailor().tailor(resume, jd)
    result = CoverLetterGenerator().generate(
        tailoring.tailored_resume,
        jd,
        gap_report=tailoring.gap_report,
        company_name="Acme",
        role_title="AI Developer",
    )

    assert result.docx.base64_content
    assert result.pdf.base64_content
    assert "AI Developer" in result.raw_text
    assert "Acme" in result.raw_text
    assert "ChatGPT" in result.raw_text
    assert "Prompt Engineering" in result.raw_text
    assert "Bubble" not in result.raw_text
