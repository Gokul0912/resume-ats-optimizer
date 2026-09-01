from backend.app.models.schemas import (
    AtsCheckResult,
    AtsRuleCheck,
    AtsRuleStatus,
    ContactInfo,
    GapReport,
    MatchResult,
    RequirementMatch,
    ScoreBreakdown,
    StructuredResume,
)
from backend.app.services.scorer import Scorer


def test_scorer_applies_blueprint_weights() -> None:
    resume = StructuredResume(
        contact=ContactInfo(email="jane@example.com", phone="+1 555 123 4567"),
        summary="Backend engineer",
        skills=["Python"],
    )
    match = MatchResult(
        gap_report=GapReport(),
        exact_keyword_coverage=0.8,
        semantic_coverage=0.6,
    )
    ats = AtsCheckResult(checks=[], format_compliance_score=0.9, failed_count=0, warning_count=0)

    result = Scorer().score(resume, match, ats)

    assert result.breakdown == ScoreBreakdown(
        keyword_coverage=0.8,
        semantic_relevance=0.6,
        format_compliance=0.9,
        completeness=0.571,
    )
    assert result.overall == 74.6


def test_scorer_recommends_missing_terms_and_format_fixes() -> None:
    resume = StructuredResume()
    match = MatchResult(
        gap_report=GapReport(
            missing=[
                RequirementMatch(
                    term="Kubernetes",
                    weight=1.0,
                    best_match_score=0.1,
                )
            ]
        ),
        exact_keyword_coverage=0.1,
        semantic_coverage=0.2,
    )
    ats = AtsCheckResult(
        checks=[
            AtsRuleCheck(
                code="contact_info",
                title="Contact info",
                status=AtsRuleStatus.failed,
                message="Missing contact info",
            )
        ],
        format_compliance_score=0.5,
        failed_count=1,
        warning_count=0,
    )

    result = Scorer().score(resume, match, ats)

    assert any("Kubernetes" in recommendation for recommendation in result.recommendations)
    assert any("Contact info" in recommendation for recommendation in result.recommendations)
