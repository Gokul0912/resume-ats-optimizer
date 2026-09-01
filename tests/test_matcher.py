from backend.app.models.schemas import (
    ContactInfo,
    ExperienceItem,
    RankedKeyword,
    ResumeBullet,
    StructuredJobDescription,
    StructuredResume,
)
from backend.app.services.matcher import Matcher


def test_matcher_reports_exact_and_missing_keywords() -> None:
    resume = StructuredResume(
        contact=ContactInfo(email="jane@example.com", phone="+1 555 123 4567"),
        skills=["Python", "FastAPI", "PostgreSQL"],
        experience=[
            ExperienceItem(
                title="Backend Engineer",
                company="Acme",
                bullets=[
                    ResumeBullet(
                        id="b1",
                        text="Built FastAPI services and optimized PostgreSQL queries.",
                        verb="Built",
                    )
                ],
            )
        ],
    )
    jd = StructuredJobDescription(
        keywords_ranked=[
            RankedKeyword(term="Python", weight=1.0, frequency=2, category="hard_skill"),
            RankedKeyword(term="Kubernetes", weight=1.0, frequency=1, category="hard_skill"),
        ]
    )

    result = Matcher().match(resume, jd)

    assert result.exact_keyword_coverage == 0.5
    assert [item.term for item in result.gap_report.covered] == ["Python"]
    assert [item.term for item in result.gap_report.missing] == ["Kubernetes"]


def test_matcher_uses_resume_bullets_as_match_sources() -> None:
    resume = StructuredResume(
        experience=[
            ExperienceItem(
                bullets=[
                    ResumeBullet(
                        id="b1",
                        text="Designed REST APIs for customer onboarding workflows.",
                    )
                ]
            )
        ]
    )
    jd = StructuredJobDescription(
        keywords_ranked=[
            RankedKeyword(term="REST APIs", weight=0.9, frequency=1, category="hard_skill")
        ]
    )

    result = Matcher().match(resume, jd)

    assert result.gap_report.covered[0].best_match_source is not None
    assert result.gap_report.covered[0].best_match_source.id == "b1"


def test_matcher_uses_bullet_tags_as_searchable_evidence() -> None:
    resume = StructuredResume(
        experience=[
            ExperienceItem(
                bullets=[
                    ResumeBullet(
                        id="b1",
                        text="Built a retrieval workflow for support answers.",
                        tags=["RAG", "Vector Databases"],
                    )
                ]
            )
        ]
    )
    jd = StructuredJobDescription(
        keywords_ranked=[
            RankedKeyword(term="Vector Databases", weight=1.0, frequency=1, category="hard_skill")
        ]
    )

    result = Matcher().match(resume, jd)

    assert result.exact_keyword_coverage == 1.0
    assert result.gap_report.covered[0].best_match_source is not None
    assert result.gap_report.covered[0].best_match_source.id == "b1"
