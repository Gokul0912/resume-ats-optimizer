from __future__ import annotations

import re

from backend.app.models.schemas import (
    InterviewEvidence,
    LinkedInProfileSuggestion,
    OutreachMessageResult,
    StructuredJobDescription,
    StructuredResume,
)


class ProfileOutreachGenerator:
    def linkedin_profile(
        self,
        resume: StructuredResume,
        target_titles: list[str],
        jd: StructuredJobDescription | None = None,
    ) -> LinkedInProfileSuggestion:
        focus = self._keyword_focus(resume, target_titles, jd)
        evidence = self._top_evidence(resume, focus, limit=3)
        primary_title = self._clean(target_titles[0]) if target_titles else self._infer_title(resume, jd)
        headline = self._headline(primary_title, focus)
        about = self._about(primary_title, focus, evidence)
        warnings = []
        if not evidence:
            warnings.append("No strong resume evidence found; review and add real project or work proof.")

        return LinkedInProfileSuggestion(
            headline=headline,
            about=about,
            keyword_focus=focus,
            evidence_used=evidence,
            warnings=warnings,
        )

    def outreach_message(
        self,
        resume: StructuredResume,
        company_name: str,
        role_title: str,
        jd: StructuredJobDescription | None = None,
        recipient_name: str | None = None,
        recipient_role: str | None = None,
        channel: str = "linkedin",
    ) -> OutreachMessageResult:
        focus = self._keyword_focus(resume, [role_title], jd)
        evidence = self._top_evidence(resume, focus, limit=2)
        greeting = f"Hi {self._clean(recipient_name)}," if recipient_name else "Hi,"
        recipient_context = (
            f" I saw your work as {self._clean(recipient_role)} at {self._clean(company_name)}."
            if recipient_role
            else ""
        )
        evidence_line = self._evidence_sentence(evidence)
        message = (
            f"{greeting}\n\n"
            f"I am exploring the {self._clean(role_title)} role at {self._clean(company_name)}."
            f"{recipient_context} My background lines up with {self._join(focus[:4])}."
        )
        if evidence_line:
            message += f" {evidence_line}"
        message += (
            "\n\nWould you be open to sharing what the team values most for this role or who the right "
            "person is to speak with?"
        )
        if channel.lower() != "linkedin":
            message += "\n\nBest,"

        warnings = []
        if not evidence:
            warnings.append("No matched resume evidence was found; personalize before sending.")

        return OutreachMessageResult(
            subject=f"Question about {self._clean(role_title)} at {self._clean(company_name)}"
            if channel.lower() != "linkedin"
            else None,
            message=message,
            evidence_used=evidence,
            warnings=warnings,
        )

    def _headline(self, title: str, focus: list[str]) -> str:
        parts = [title]
        if focus:
            parts.append(" | ".join(focus[:3]))
        headline = " | ".join(part for part in parts if part)
        return headline[:220]

    def _about(
        self,
        title: str,
        focus: list[str],
        evidence: list[InterviewEvidence],
    ) -> str:
        lines = [
            f"I build practical software for {title.lower()} roles, with a focus on {self._join(focus[:5])}.",
        ]
        if evidence:
            lines.append(
                "Recent evidence includes "
                + " ".join(item.text.rstrip(".") + "." for item in evidence[:2])
            )
        lines.append(
            "I care about maintainable implementation, clear tradeoffs, and shipping work that is easy to operate and improve."
        )
        return "\n\n".join(lines)

    def _keyword_focus(
        self,
        resume: StructuredResume,
        target_titles: list[str],
        jd: StructuredJobDescription | None,
    ) -> list[str]:
        terms: list[str] = []
        if jd:
            terms.extend(keyword.term for keyword in jd.keywords_ranked[:8])
            terms.extend(jd.hard_skills[:8])
        terms.extend(target_titles)
        terms.extend(resume.skills[:12])
        for project in resume.projects[:6]:
            terms.extend(project.tech)
            if project.domain:
                terms.append(project.domain)
        return self._dedupe([self._clean_term(term) for term in terms])[:12]

    def _top_evidence(
        self,
        resume: StructuredResume,
        focus: list[str],
        limit: int,
    ) -> list[InterviewEvidence]:
        query_terms = {token for term in focus for token in self._tokens(term)}
        scored: list[tuple[float, InterviewEvidence]] = []
        for source_id, source_type, text, tags in self._evidence_units(resume):
            evidence_terms = set(self._tokens(" ".join([text, *tags])))
            overlap = len(query_terms & evidence_terms)
            metric_boost = 0.25 if re.search(r"\d", text) else 0.0
            score = min(1.0, overlap / 5 + metric_boost)
            if score > 0:
                scored.append(
                    (
                        score,
                        InterviewEvidence(
                            source_id=source_id,
                            source_type=source_type,
                            text=text,
                            score=round(score, 3),
                        ),
                    )
                )
        return [item for _, item in sorted(scored, key=lambda pair: -pair[0])[:limit]]

    def _evidence_units(self, resume: StructuredResume) -> list[tuple[str, str, str, list[str]]]:
        units: list[tuple[str, str, str, list[str]]] = []
        for job_index, job in enumerate(resume.experience):
            context = " | ".join(part for part in [job.title, job.company] if part)
            for bullet in job.bullets:
                text = f"{context}: {bullet.text}" if context else bullet.text
                units.append((bullet.id or f"experience_{job_index}", "experience", text, bullet.tags))
        for project_index, project in enumerate(resume.projects):
            project_context = " | ".join(
                part
                for part in [project.name, project.domain, project.description, " ".join(project.tech)]
                if part
            )
            if project_context:
                units.append((project.id or f"project_{project_index}", "project", project_context, project.tech))
            for bullet in project.bullets:
                text = f"{project.name}: {bullet.text}" if project.name else bullet.text
                units.append(
                    (
                        bullet.id or f"project_{project_index}_bullet",
                        "project",
                        text,
                        bullet.tags + project.tech,
                    )
                )
        return units

    def _evidence_sentence(self, evidence: list[InterviewEvidence]) -> str:
        if not evidence:
            return ""
        return "Relevant evidence: " + " ".join(item.text.rstrip(".") + "." for item in evidence[:2])

    def _infer_title(self, resume: StructuredResume, jd: StructuredJobDescription | None) -> str:
        if jd and jd.role_title:
            return jd.role_title
        for item in resume.experience:
            if item.title:
                return item.title
        return "Software Engineer"

    def _join(self, values: list[str]) -> str:
        cleaned = self._dedupe(values)
        if not cleaned:
            return "the role's core requirements"
        if len(cleaned) == 1:
            return cleaned[0]
        return ", ".join(cleaned[:-1]) + f", and {cleaned[-1]}"

    def _clean_term(self, value: str) -> str:
        cleaned = self._clean(value)
        return re.sub(r"^[A-Za-z /&]+ - ", "", cleaned)

    def _clean(self, value: str | None) -> str:
        return re.sub(r"\s+", " ", value or "").strip()

    def _tokens(self, text: str) -> list[str]:
        return re.findall(r"[a-z0-9+#./-]+", text.lower())

    def _dedupe(self, values: list[str]) -> list[str]:
        seen: set[str] = set()
        deduped: list[str] = []
        for value in values:
            cleaned = self._clean(value)
            key = cleaned.casefold()
            if cleaned and key not in seen:
                seen.add(key)
                deduped.append(cleaned)
        return deduped
