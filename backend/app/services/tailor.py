from __future__ import annotations

import re
from copy import deepcopy

from backend.app.models.schemas import (
    ProjectItem,
    StructuredJobDescription,
    StructuredResume,
    TailoringGapEntry,
    TailorResult,
)


class ResumeTailor:
    def tailor(self, resume: StructuredResume, jd: StructuredJobDescription) -> TailorResult:
        tailored = deepcopy(resume)
        tailored.projects = self._select_relevant_projects(tailored.projects, jd)
        entries: list[TailoringGapEntry] = []

        for term in self._requirements(jd):
            classification = self._classify(term, tailored)
            entries.append(classification)
            if classification.tier == 1:
                self._apply_tier_one(term, tailored, classification)
            elif classification.tier == 2:
                self._apply_tier_two(term, tailored, classification)

        return TailorResult(tailored_resume=tailored, gap_report=entries)

    def _select_relevant_projects(
        self,
        projects: list[ProjectItem],
        jd: StructuredJobDescription,
        max_projects: int = 4,
    ) -> list[ProjectItem]:
        if len(projects) <= max_projects:
            return projects

        terms = [term.casefold() for term in self._requirements(jd)]
        jd_words = set(re.findall(r"[a-z0-9+#.]+", " ".join(terms).casefold()))
        scored: list[tuple[float, int, ProjectItem]] = []
        for index, project in enumerate(projects):
            text = self._project_text(project).casefold()
            score = 0.0
            for term in terms:
                if term and term in text:
                    score += 4.0
            project_words = set(re.findall(r"[a-z0-9+#.]+", text))
            score += len(jd_words & project_words) * 0.35
            scored.append((score, index, project))

        positive_scores = [item for item in scored if item[0] > 0]
        ranked = sorted(positive_scores or scored, key=lambda item: (-item[0], item[1]))
        selected = ranked[:max_projects]
        return [project for _, _, project in sorted(selected, key=lambda item: item[1])]

    def _requirements(self, jd: StructuredJobDescription) -> list[str]:
        terms = [keyword.term for keyword in jd.keywords_ranked]
        terms.extend(jd.hard_skills)
        terms.extend(jd.soft_skills)
        return self._dedupe(terms)

    def _classify(self, term: str, resume: StructuredResume) -> TailoringGapEntry:
        resume_text = self._resume_text(resume)
        exact = self._find_exact(term, resume_text)
        if exact:
            return TailoringGapEntry(term=term, tier=1, evidence=exact)

        synonym_evidence = self._synonym_evidence(term, resume)
        if synonym_evidence:
            return TailoringGapEntry(term=term, tier=1, evidence=synonym_evidence)

        implied_evidence = self._implied_evidence(term, resume)
        if implied_evidence:
            return TailoringGapEntry(
                term=term,
                tier=2,
                evidence=implied_evidence,
                added_to=["skills", self._best_evidence_id(term, resume)],
            )

        return TailoringGapEntry(
            term=term,
            tier=3,
            evidence=None,
            suggestion=self._gap_suggestion(term, resume),
        )

    def _apply_tier_one(
        self,
        term: str,
        resume: StructuredResume,
        entry: TailoringGapEntry,
    ) -> None:
        if term.casefold() != "chatgpt":
            if not self._has_skill(resume, term):
                resume.skills.append(term)
                entry.added_to.append("skills")
            return

        for index, skill in enumerate(resume.skills):
            if re.search(r"\bopenai\b", skill, re.I) and "chatgpt" not in skill.lower():
                resume.skills[index] = re.sub(
                    r"\bOpenAI\b",
                    "OpenAI (ChatGPT API)",
                    skill,
                    count=1,
                    flags=re.I,
                )
                entry.added_to.append(f"skills.{index}")
                return
        if not self._has_skill(resume, term):
            resume.skills.append(term)
            entry.added_to.append("skills")

    def _apply_tier_two(
        self,
        term: str,
        resume: StructuredResume,
        entry: TailoringGapEntry,
    ) -> None:
        if not self._has_skill(resume, term):
            resume.skills.append(term)
            if "skills" not in entry.added_to:
                entry.added_to.insert(0, "skills")

    def _synonym_evidence(self, term: str, resume: StructuredResume) -> str | None:
        if term.casefold() == "chatgpt":
            for unit_id, text in self._resume_units(resume):
                if re.search(r"\bopenai\b", text, re.I):
                    return text
        return None

    def _implied_evidence(self, term: str, resume: StructuredResume) -> str | None:
        if term.casefold() != "prompt engineering":
            return None

        evidence = [
            text
            for _, text in self._resume_units(resume)
            if re.search(r"\bprompt[- ]based\b|\bprompt\b", text, re.I)
            or (re.search(r"\brag\b", text, re.I) and re.search(r"\bopenai\b|\bllm\b", text, re.I))
        ]
        return "; ".join(self._dedupe(evidence)[:3]) or None

    def _best_evidence_id(self, term: str, resume: StructuredResume) -> str:
        if term.casefold() == "prompt engineering":
            for unit_id, text in self._resume_units(resume):
                if re.search(r"\bprompt[- ]based\b|\bprompt\b", text, re.I):
                    return unit_id
        return "resume"

    def _find_exact(self, term: str, resume_text: str) -> str | None:
        normalized = term.strip().lower()
        if not normalized:
            return None
        if re.search(rf"(?<![\w+#/-]){re.escape(normalized)}(?![\w+#/-])", resume_text.lower()):
            return term
        return None

    def _resume_text(self, resume: StructuredResume) -> str:
        return "\n".join(text for _, text in self._resume_units(resume))

    def _resume_units(self, resume: StructuredResume) -> list[tuple[str, str]]:
        units: list[tuple[str, str]] = []
        if resume.summary:
            units.append(("summary", resume.summary))
        units.extend((f"skills.{index}", skill) for index, skill in enumerate(resume.skills))
        for job_index, job in enumerate(resume.experience):
            for bullet in job.bullets:
                units.append((bullet.id or f"experience.{job_index}", bullet.text))
        for project_index, project in enumerate(resume.projects):
            project_text = self._project_text(project)
            if project_text:
                units.append((f"projects.{project_index}", project_text))
            for bullet in project.bullets:
                units.append((bullet.id or f"projects.{project_index}", bullet.text))
        return units

    def _project_text(self, project: ProjectItem) -> str:
        parts = [
            project.name,
            project.description,
            project.domain,
            project.repo_url,
            project.demo_url,
            " ".join(project.tech),
            " ".join(bullet.text for bullet in project.bullets),
        ]
        return " ".join(part for part in parts if part)

    def _has_skill(self, resume: StructuredResume, term: str) -> bool:
        return any(re.search(rf"(?<![\w+#/-]){re.escape(term)}(?![\w+#/-])", skill, re.I) for skill in resume.skills)

    def _gap_suggestion(self, term: str, resume: StructuredResume) -> str:
        skills = ", ".join(resume.skills[:4])
        context = f" using your existing {skills} background" if skills else ""
        return (
            f"Build a focused {term} proof project{context}; add one defensible result line, "
            "then re-run tailoring after the evidence exists."
        )

    def _dedupe(self, values: list[str]) -> list[str]:
        seen: set[str] = set()
        deduped: list[str] = []
        for value in values:
            key = value.casefold()
            if key in seen:
                continue
            seen.add(key)
            deduped.append(value)
        return deduped
