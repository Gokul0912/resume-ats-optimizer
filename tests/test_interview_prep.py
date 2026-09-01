from backend.app.models.schemas import (
    ExperienceItem,
    RankedKeyword,
    ResumeBullet,
    StructuredJobDescription,
    StructuredResume,
)
from backend.app.services.interview_prep import InterviewPrepGenerator


def test_interview_prep_maps_questions_to_resume_evidence() -> None:
    resume = StructuredResume(
        experience=[
            ExperienceItem(
                company="Acme",
                title="Backend Engineer",
                bullets=[
                    ResumeBullet(
                        id="b1",
                        text="Built FastAPI services and reduced API latency by 35%.",
                        tags=["FastAPI", "performance", "API"],
                    )
                ],
            )
        ]
    )
    jd = StructuredJobDescription(
        company_name="Acme AI",
        role_title="Platform Engineer",
        hard_skills=["FastAPI", "Python"],
        soft_skills=["Collaboration"],
        responsibilities=["Build reliable APIs and improve platform performance."],
        keywords_ranked=[
            RankedKeyword(term="FastAPI", weight=1.0, frequency=2, category="hard_skill"),
            RankedKeyword(term="Python", weight=0.8, frequency=1, category="hard_skill"),
        ],
    )

    result = InterviewPrepGenerator().generate(jd, resume)

    assert result.role_title == "Platform Engineer"
    assert result.company_name == "Acme AI"
    assert result.behavioral_questions
    assert result.technical_questions
    assert result.technical_questions[0].answer_skeleton.evidence is not None
    assert result.technical_questions[0].answer_skeleton.evidence.source_id == "b1"
    assert "35%" in result.technical_questions[0].answer_skeleton.result


def test_interview_prep_flags_questions_without_grounded_evidence() -> None:
    jd = StructuredJobDescription(
        hard_skills=["Kubernetes"],
        keywords_ranked=[
            RankedKeyword(term="Kubernetes", weight=1.0, frequency=1, category="hard_skill")
        ],
    )

    result = InterviewPrepGenerator().generate(jd, StructuredResume())

    assert result.technical_questions[0].answer_skeleton.evidence is None
    assert result.technical_questions[0].answer_skeleton.warnings
    assert "Kubernetes" in result.evidence_gaps
