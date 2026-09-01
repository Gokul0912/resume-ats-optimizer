from backend.app.models.schemas import (
    ExperienceItem,
    ProjectItem,
    RankedKeyword,
    ResumeBullet,
    StructuredJobDescription,
    StructuredResume,
)
from backend.app.services.profile_outreach import ProfileOutreachGenerator


def test_linkedin_profile_uses_resume_evidence_and_target_keywords() -> None:
    resume = StructuredResume(
        skills=["Python", "FastAPI", "React"],
        experience=[
            ExperienceItem(
                title="Backend Engineer",
                company="Acme",
                bullets=[
                    ResumeBullet(
                        id="b1",
                        text="Built FastAPI services and reduced API latency by 35%.",
                        tags=["FastAPI", "API", "performance"],
                    )
                ],
            )
        ],
    )
    jd = StructuredJobDescription(
        role_title="AI Platform Engineer",
        hard_skills=["FastAPI", "Python"],
        keywords_ranked=[
            RankedKeyword(term="FastAPI", weight=1, frequency=1, category="hard_skill")
        ],
    )

    result = ProfileOutreachGenerator().linkedin_profile(
        resume,
        target_titles=["AI Platform Engineer"],
        jd=jd,
    )

    assert "AI Platform Engineer" in result.headline
    assert "FastAPI" in result.headline
    assert "35%" in result.about
    assert result.evidence_used[0].source_id == "b1"
    assert not result.warnings


def test_outreach_message_is_specific_without_claiming_referral() -> None:
    resume = StructuredResume(
        projects=[
            ProjectItem(
                name="AI Support Tool",
                tech=["RAG", "Python"],
                bullets=[
                    ResumeBullet(
                        id="p1",
                        text="Built a RAG support assistant with Python.",
                        tags=["RAG", "Python"],
                    )
                ],
            )
        ]
    )

    result = ProfileOutreachGenerator().outreach_message(
        resume,
        company_name="Acme AI",
        role_title="AI Engineer",
        recipient_name="Sam",
        recipient_role="Staff Engineer",
    )

    assert result.subject is None
    assert "Hi Sam," in result.message
    assert "AI Engineer" in result.message
    assert "Acme AI" in result.message
    assert "RAG" in result.message
    assert "referral" not in result.message.lower()


def test_profile_generation_warns_when_no_evidence_exists() -> None:
    result = ProfileOutreachGenerator().linkedin_profile(
        StructuredResume(),
        target_titles=["Backend Engineer"],
    )

    assert result.warnings
    assert not result.evidence_used
