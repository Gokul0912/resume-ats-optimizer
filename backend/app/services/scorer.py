from __future__ import annotations

from backend.app.models.schemas import (
    AtsCheckResult,
    MatchResult,
    ScoreBreakdown,
    ScoreResult,
    StructuredResume,
)


SCORE_WEIGHTS = {
    "keyword_coverage": 0.45,
    "semantic_relevance": 0.20,
    "format_compliance": 0.20,
    "completeness": 0.15,
}


class Scorer:
    def score(
        self,
        resume: StructuredResume,
        match_result: MatchResult,
        ats_result: AtsCheckResult,
    ) -> ScoreResult:
        completeness = self._completeness_score(resume)
        breakdown = ScoreBreakdown(
            keyword_coverage=match_result.exact_keyword_coverage,
            semantic_relevance=match_result.semantic_coverage,
            format_compliance=ats_result.format_compliance_score,
            completeness=completeness,
        )
        weighted = (
            SCORE_WEIGHTS["keyword_coverage"] * breakdown.keyword_coverage
            + SCORE_WEIGHTS["semantic_relevance"] * breakdown.semantic_relevance
            + SCORE_WEIGHTS["format_compliance"] * breakdown.format_compliance
            + SCORE_WEIGHTS["completeness"] * breakdown.completeness
        )

        return ScoreResult(
            overall=round(weighted * 100, 1),
            breakdown=breakdown,
            weights=SCORE_WEIGHTS,
            recommendations=self._recommendations(resume, match_result, ats_result, breakdown),
        )

    def _completeness_score(self, resume: StructuredResume) -> float:
        checks = {
            "contact_email": bool(resume.contact.email),
            "contact_phone": bool(resume.contact.phone),
            "summary": bool(resume.summary),
            "skills": bool(resume.skills),
            "experience": bool(resume.experience),
            "experience_bullets": any(job.bullets for job in resume.experience),
            "education": bool(resume.education),
        }
        return round(sum(checks.values()) / len(checks), 3)

    def _recommendations(
        self,
        resume: StructuredResume,
        match_result: MatchResult,
        ats_result: AtsCheckResult,
        breakdown: ScoreBreakdown,
    ) -> list[str]:
        recommendations: list[str] = []
        missing_terms = [item.term for item in match_result.gap_report.missing[:5]]
        partial_terms = [item.term for item in match_result.gap_report.partial[:5]]

        if missing_terms:
            recommendations.append(
                "Review missing JD terms for truthful coverage: " + ", ".join(missing_terms) + "."
            )
        if partial_terms:
            recommendations.append(
                "Strengthen weakly matched resume evidence for: " + ", ".join(partial_terms) + "."
            )
        if breakdown.keyword_coverage < 0.6:
            recommendations.append("Increase exact keyword coverage without adding unsupported claims.")
        if breakdown.format_compliance < 0.8:
            failing = [check.title for check in ats_result.checks if check.status == "failed"]
            if failing:
                recommendations.append("Fix ATS format failures: " + ", ".join(failing) + ".")
        if not resume.contact.email or not resume.contact.phone:
            recommendations.append("Add plain-text email and phone near the top of the resume.")
        if not resume.experience:
            recommendations.append("Add an Experience section with role-specific bullets.")

        return recommendations
