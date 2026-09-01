from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from backend.app.models.schemas import (
    ApplicationStatus,
    KeywordGapAggregate,
    MultiJDGapAnalysisResult,
    StructuredJobDescription,
    StructuredResume,
    WeeklyDashboardResult,
)
from backend.app.services.application_tracker import ApplicationTrackerStore
from backend.app.services.jd_parser import JDParser
from backend.app.services.matcher import Matcher


RESPONDED_STATUSES = {
    ApplicationStatus.phone_screen,
    ApplicationStatus.interview,
    ApplicationStatus.offer,
    ApplicationStatus.rejected,
}
ACTIVE_APPLICATION_STATUSES = RESPONDED_STATUSES | {ApplicationStatus.applied}
INTERVIEW_STATUSES = {ApplicationStatus.interview, ApplicationStatus.offer}


@dataclass
class _KeywordAccumulator:
    term: str
    category: str | None = None
    missing_count: int = 0
    partial_count: int = 0
    covered_count: int = 0
    weights: list[float] = field(default_factory=list)
    sample_roles: list[str] = field(default_factory=list)

    def add(self, bucket: str, weight: float, role: str | None) -> None:
        if bucket == "missing":
            self.missing_count += 1
        elif bucket == "partial":
            self.partial_count += 1
        else:
            self.covered_count += 1
        self.weights.append(weight)
        if role and role not in self.sample_roles:
            self.sample_roles.append(role)

    def to_result(self) -> KeywordGapAggregate:
        average_weight = sum(self.weights) / len(self.weights) if self.weights else 0.0
        priority_score = (
            self.missing_count * 2.0
            + self.partial_count
            + average_weight
            + (0.5 if self.category in {"hard_skill", "qualification"} else 0.0)
        )
        return KeywordGapAggregate(
            term=self.term,
            category=self.category,
            missing_count=self.missing_count,
            partial_count=self.partial_count,
            covered_count=self.covered_count,
            average_weight=round(average_weight, 3),
            priority_score=round(priority_score, 3),
            sample_roles=self.sample_roles[:5],
        )


class JobSearchAnalytics:
    def __init__(
        self,
        tracker: ApplicationTrackerStore | None = None,
        jd_parser: JDParser | None = None,
        matcher: Matcher | None = None,
    ) -> None:
        self.tracker = tracker
        self.jd_parser = jd_parser or JDParser()
        self.matcher = matcher or Matcher()

    def analyze_multi_jd_gaps(
        self,
        raw_job_descriptions: list[str],
        resume: StructuredResume | None = None,
        allow_remote: bool = False,
    ) -> MultiJDGapAnalysisResult:
        cleaned_descriptions = [
            " ".join(description.split())
            for description in raw_job_descriptions
            if len(description.strip()) >= 20
        ][:20]
        if not cleaned_descriptions:
            return MultiJDGapAnalysisResult(analyzed_count=0)

        resume_to_match = resume or StructuredResume()
        accumulators: dict[str, _KeywordAccumulator] = {}

        for raw_text in cleaned_descriptions:
            parsed = self.jd_parser.parse(raw_text, allow_remote=allow_remote)
            role_label = self._role_label(parsed.structured)
            match_result = self.matcher.match(resume_to_match, parsed.structured)
            for bucket_name in ("missing", "partial", "covered"):
                for item in getattr(match_result.gap_report, bucket_name):
                    key = item.term.casefold()
                    accumulator = accumulators.setdefault(
                        key,
                        _KeywordAccumulator(term=item.term, category=item.category),
                    )
                    accumulator.add(bucket_name, item.weight, role_label)

        aggregates = [accumulator.to_result() for accumulator in accumulators.values()]
        recurring_gaps = sorted(
            [item for item in aggregates if item.missing_count or item.partial_count],
            key=lambda item: (-item.priority_score, item.term.casefold()),
        )
        covered_keywords = sorted(
            [item for item in aggregates if item.covered_count and not item.missing_count],
            key=lambda item: (-item.covered_count, -item.average_weight, item.term.casefold()),
        )

        return MultiJDGapAnalysisResult(
            analyzed_count=len(cleaned_descriptions),
            recurring_gaps=recurring_gaps[:20],
            covered_keywords=covered_keywords[:12],
            recommendations=self._recommendations(recurring_gaps, len(cleaned_descriptions)),
        )

    def weekly_dashboard(
        self,
        tracker: ApplicationTrackerStore | None = None,
        today: date | None = None,
    ) -> WeeklyDashboardResult:
        store = tracker or self.tracker
        if store is None:
            raise ValueError("Application tracker store is required for dashboard analytics.")

        period_end = today or date.today()
        period_start = period_end - timedelta(days=6)
        applications = store.list()
        weekly = [
            application
            for application in applications
            if application.date_applied
            and period_start <= application.date_applied <= period_end
            and application.status in ACTIVE_APPLICATION_STATUSES
        ]
        status_counts: dict[str, int] = {}
        for application in weekly:
            status_counts[application.status.value] = status_counts.get(application.status.value, 0) + 1

        responded = [item for item in weekly if item.status in RESPONDED_STATUSES]
        interviews = [item for item in weekly if item.status in INTERVIEW_STATUSES]
        response_days = [
            (item.updated_at.date() - item.date_applied).days
            for item in responded
            if item.date_applied and item.updated_at.date() >= item.date_applied
        ]
        due_count = len(store.due_followups(today=period_end))
        response_rate = round(len(responded) / len(weekly), 3) if weekly else 0.0
        interview_rate = round(len(interviews) / len(weekly), 3) if weekly else 0.0

        return WeeklyDashboardResult(
            period_start=period_start,
            period_end=period_end,
            applications_sent=len(weekly),
            response_rate=response_rate,
            interview_conversion_rate=interview_rate,
            average_days_to_response=round(sum(response_days) / len(response_days), 1)
            if response_days
            else None,
            due_follow_ups_count=due_count,
            status_counts=status_counts,
            diagnosis=self._dashboard_diagnosis(
                sent=len(weekly),
                response_rate=response_rate,
                interview_rate=interview_rate,
                due_followups=due_count,
            ),
        )

    def _role_label(self, jd: StructuredJobDescription) -> str | None:
        parts = [part for part in (jd.company_name, jd.role_title) if part]
        return " - ".join(parts) if parts else jd.role_title or jd.company_name

    def _recommendations(
        self,
        recurring_gaps: list[KeywordGapAggregate],
        analyzed_count: int,
    ) -> list[str]:
        recommendations = []
        for item in recurring_gaps[:5]:
            frequency = item.missing_count + item.partial_count
            if analyzed_count and frequency / analyzed_count >= 0.4:
                recommendations.append(
                    f"Prioritize {item.term}: weak or missing in {frequency} of {analyzed_count} target JDs."
                )
            else:
                recommendations.append(
                    f"Add proof for {item.term} if it matches your real experience."
                )
        return recommendations

    def _dashboard_diagnosis(
        self,
        sent: int,
        response_rate: float,
        interview_rate: float,
        due_followups: int,
    ) -> list[str]:
        diagnosis = []
        if sent == 0:
            diagnosis.append("No applications logged this week. The top-of-funnel is inactive.")
        elif sent < 5:
            diagnosis.append("Application volume is low this week; increase qualified submissions before judging conversion.")
        if sent >= 5 and response_rate < 0.1:
            diagnosis.append("Response rate is weak. Tighten targeting, referrals, and first-message relevance.")
        if response_rate >= 0.1 and interview_rate < 0.05:
            diagnosis.append("Responses are not becoming interviews. Review resume proof, role fit, and recruiter follow-through.")
        if due_followups:
            diagnosis.append(f"{due_followups} follow-up action{'s are' if due_followups != 1 else ' is'} due.")
        if not diagnosis:
            diagnosis.append("Funnel is moving; keep tracking outcomes and compare next week.")
        return diagnosis
