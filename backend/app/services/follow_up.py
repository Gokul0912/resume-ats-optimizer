from __future__ import annotations

from datetime import date, timedelta

from backend.app.models.schemas import ApplicationRecord, FollowUpDraftResult


class FollowUpDraftGenerator:
    def draft(
        self,
        application: ApplicationRecord,
        sender_name: str | None = None,
        recruiter_name: str | None = None,
        today: date | None = None,
    ) -> FollowUpDraftResult:
        today = today or date.today()
        greeting = f"Hi {recruiter_name.strip()}," if recruiter_name and recruiter_name.strip() else "Hi,"
        subject = f"Following up on {application.role} at {application.company}"
        applied_line = (
            f"I wanted to follow up on my application for the {application.role} role, submitted on "
            f"{application.date_applied.isoformat()}."
            if application.date_applied
            else f"I wanted to follow up on my application for the {application.role} role."
        )
        strengths = self._strength_line(application)
        closing = (
            "I remain interested in the opportunity and would appreciate any update on the hiring "
            "timeline or next steps."
        )
        signature = sender_name.strip() if sender_name and sender_name.strip() else "Thank you"
        body_parts = [greeting, "", applied_line]
        if strengths:
            body_parts.extend(["", strengths])
        body_parts.extend(["", closing, "", f"Best,", signature])

        return FollowUpDraftResult(
            application_id=application.id,
            subject=subject,
            body="\n".join(body_parts),
            recommended_next_follow_up_date=today + timedelta(days=7),
        )

    def _strength_line(self, application: ApplicationRecord) -> str | None:
        keywords = application.matched_keywords[:4]
        if not keywords:
            return None
        if len(keywords) == 1:
            joined = keywords[0]
        else:
            joined = ", ".join(keywords[:-1]) + f", and {keywords[-1]}"
        score_context = (
            f" My tailored resume scored {round(application.keyword_score)} for this match."
            if application.keyword_score is not None
            else ""
        )
        return f"My background is closely aligned with the role's needs around {joined}.{score_context}"
