from __future__ import annotations

import re

from backend.app.models.schemas import (
    GapReport,
    MatchResult,
    RankedKeyword,
    RequirementMatch,
    ResumeUnit,
    StructuredJobDescription,
    StructuredResume,
)
from backend.app.services.embedder import Embedder, create_embedder


COVERED_THRESHOLD = 0.65
PARTIAL_THRESHOLD = 0.45


class Matcher:
    def __init__(self, embedder: Embedder | None = None) -> None:
        self.embedder = embedder or create_embedder()

    def match(self, resume: StructuredResume, jd: StructuredJobDescription) -> MatchResult:
        requirements = self._requirements(jd)
        resume_units = self._resume_units(resume)

        if not requirements:
            return MatchResult(
                gap_report=GapReport(),
                exact_keyword_coverage=0.0,
                semantic_coverage=0.0,
                resume_units=resume_units,
            )

        unit_vectors = self.embedder.embed_many([unit.text for unit in resume_units])
        gap_report = GapReport()
        exact_weight = 0.0
        semantic_weight = 0.0
        total_weight = sum(requirement.weight for requirement in requirements) or 1.0
        resume_text = "\n".join(unit.text for unit in resume_units).lower()
        normalized_resume_text = self._normalize_match_text(resume_text)

        for requirement in requirements:
            requirement_vector = self.embedder.embed(requirement.term)
            best_score = 0.0
            best_unit: ResumeUnit | None = None

            for unit, unit_vector in zip(resume_units, unit_vectors, strict=False):
                score = self.embedder.cosine(requirement_vector, unit_vector)
                if score > best_score:
                    best_score = score
                    best_unit = unit

            exact_match = self._has_exact_match(requirement.term, normalized_resume_text)
            if exact_match:
                exact_weight += requirement.weight

            semantic_weight += requirement.weight * best_score
            item = RequirementMatch(
                term=requirement.term,
                weight=requirement.weight,
                category=requirement.category,
                best_match_score=round(best_score, 3),
                best_match_source=best_unit,
                exact_match=exact_match,
            )

            if exact_match or best_score >= COVERED_THRESHOLD:
                gap_report.covered.append(item)
            elif best_score >= PARTIAL_THRESHOLD:
                gap_report.partial.append(item)
            else:
                gap_report.missing.append(item)

        return MatchResult(
            gap_report=gap_report,
            exact_keyword_coverage=round(exact_weight / total_weight, 3),
            semantic_coverage=round(semantic_weight / total_weight, 3),
            resume_units=resume_units,
        )

    def _requirements(self, jd: StructuredJobDescription) -> list[RankedKeyword]:
        if jd.keywords_ranked:
            return jd.keywords_ranked

        terms = jd.hard_skills + jd.soft_skills + jd.qualifications + jd.responsibilities
        return [
            RankedKeyword(term=term, weight=0.7, frequency=1, category="requirement")
            for term in self._dedupe(terms)
        ]

    def _resume_units(self, resume: StructuredResume) -> list[ResumeUnit]:
        units: list[ResumeUnit] = []

        if resume.summary:
            units.append(ResumeUnit(id="summary", kind="summary", text=resume.summary))

        for index, skill in enumerate(resume.skills):
            units.append(ResumeUnit(id=f"skill_{index}", kind="skill", text=skill))

        for job_index, job in enumerate(resume.experience):
            role_parts = [part for part in (job.title, job.company) if part]
            if role_parts:
                units.append(
                    ResumeUnit(
                        id=f"experience_{job_index}_role",
                        kind="experience_role",
                        text=" | ".join(role_parts),
                    )
                )
            for bullet in job.bullets:
                units.append(
                    ResumeUnit(
                        id=bullet.id,
                        kind="experience_bullet",
                        text=self._unit_text(bullet.text, bullet.tags, bullet.metric),
                    )
                )

        for project_index, project in enumerate(resume.projects):
            project_text = " ".join(
                part
                for part in [
                    project.name,
                    project.description,
                    project.domain,
                    project.repo_url,
                    project.demo_url,
                    " ".join(project.tech),
                ]
                if part
            )
            if project_text:
                units.append(
                    ResumeUnit(
                        id=f"project_{project_index}",
                        kind="project",
                        text=project_text,
                    )
                )
            for bullet in project.bullets:
                units.append(
                    ResumeUnit(
                        id=bullet.id,
                        kind="project_bullet",
                        text=self._unit_text(bullet.text, bullet.tags, bullet.metric),
                    )
                )

        for index, certification in enumerate(resume.certifications):
            units.append(
                ResumeUnit(id=f"certification_{index}", kind="certification", text=certification)
            )

        return units

    def _has_exact_match(self, term: str, normalized_resume_text: str) -> bool:
        normalized = self._normalize_match_text(term)
        if not normalized:
            return False
        return bool(
            re.search(rf"(?<![\w+#/-]){re.escape(normalized)}(?![\w+#/-])", normalized_resume_text)
        )

    def _unit_text(self, text: str, tags: list[str], metric: str | None) -> str:
        evidence = [text]
        if tags:
            evidence.append(" ".join(tags))
        if metric:
            evidence.append(metric)
        return " | ".join(part for part in evidence if part)

    def _normalize_match_text(self, value: str) -> str:
        normalized = value.lower()
        replacements = {
            "react.js": "react",
            "reactjs": "react",
            "nodejs": "node.js",
            "node ": "node.js ",
            "postgres ": "postgresql ",
            "restful apis": "rest api",
            "rest apis": "rest api",
            "large language models": "llm",
            "llms": "llm",
            "retrieval augmented generation": "rag",
            "tailwind css": "tailwind",
            "vector databases": "vector database",
        }
        for source, target in replacements.items():
            normalized = normalized.replace(source, target)
        return normalized

    def _dedupe(self, values: list[str]) -> list[str]:
        seen: set[str] = set()
        deduped: list[str] = []
        for value in values:
            key = value.lower()
            if key not in seen:
                seen.add(key)
                deduped.append(value)
        return deduped
