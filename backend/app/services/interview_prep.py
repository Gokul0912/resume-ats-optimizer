from __future__ import annotations

import re
from dataclasses import dataclass

from backend.app.models.schemas import (
    InterviewEvidence,
    InterviewPrepResult,
    InterviewQuestion,
    RankedKeyword,
    StarAnswerSkeleton,
    StructuredJobDescription,
    StructuredResume,
)
from backend.app.services.embedder import Embedder, create_embedder


@dataclass(frozen=True)
class EvidenceUnit:
    id: str
    kind: str
    text: str
    tags: list[str]
    metric: str | None


class InterviewPrepGenerator:
    def __init__(self, embedder: Embedder | None = None) -> None:
        self.embedder = embedder or create_embedder()

    def generate(
        self,
        jd: StructuredJobDescription,
        resume: StructuredResume | None,
        max_behavioral: int = 5,
        max_technical: int = 8,
    ) -> InterviewPrepResult:
        evidence_units = self._evidence_units(resume) if resume else []
        behavioral_prompts = self._behavioral_prompts(jd, max_behavioral)
        technical_terms = self._technical_terms(jd, max_technical)

        behavioral_questions = [
            self._question(
                question_id=f"behavioral_{index}",
                category="behavioral",
                question=prompt,
                mapped_terms=self._terms_for_prompt(prompt, jd),
                rationale="Mapped from the role responsibilities and collaboration expectations.",
                evidence_units=evidence_units,
            )
            for index, prompt in enumerate(behavioral_prompts, start=1)
        ]
        technical_questions = [
            self._question(
                question_id=f"technical_{index}",
                category="technical",
                question=f"How have you used {term} in a production or project setting?",
                mapped_terms=[term],
                rationale="Mapped from required or highly weighted technical keywords in the JD.",
                evidence_units=evidence_units,
            )
            for index, term in enumerate(technical_terms, start=1)
        ]
        evidence_gaps = self._evidence_gaps(behavioral_questions + technical_questions)

        return InterviewPrepResult(
            role_title=jd.role_title,
            company_name=jd.company_name,
            behavioral_questions=behavioral_questions,
            technical_questions=technical_questions,
            focus_areas=self._focus_areas(jd),
            evidence_gaps=evidence_gaps,
        )

    def _question(
        self,
        question_id: str,
        category: str,
        question: str,
        mapped_terms: list[str],
        rationale: str,
        evidence_units: list[EvidenceUnit],
    ) -> InterviewQuestion:
        evidence = self._best_evidence(" ".join([question, *mapped_terms]), evidence_units)
        return InterviewQuestion(
            id=question_id,
            category=category,
            question=question,
            mapped_terms=mapped_terms,
            rationale=rationale,
            answer_skeleton=self._skeleton(question, mapped_terms, evidence),
        )

    def _skeleton(
        self,
        question: str,
        mapped_terms: list[str],
        evidence: InterviewEvidence | None,
    ) -> StarAnswerSkeleton:
        if evidence is None:
            term_text = ", ".join(mapped_terms) if mapped_terms else "this responsibility"
            return StarAnswerSkeleton(
                situation=f"Choose a real project or work example related to {term_text}.",
                task="State the concrete goal, constraint, user need, or business problem you personally owned.",
                action=[
                    "Explain the technical decisions you made.",
                    "Describe collaboration, tradeoffs, and how you validated the work.",
                    "Keep the answer specific to your actual contribution.",
                ],
                result="End with a measurable or observable result. Do not invent a metric.",
                evidence=None,
                warnings=["No strong resume-bank evidence was found for this question."],
            )

        cleaned = evidence.text.rstrip(".")
        result = self._result_from_text(evidence.text)
        return StarAnswerSkeleton(
            situation=f"Use this real evidence: {cleaned}.",
            task="Frame the business or user problem that made this work necessary.",
            action=[
                "Explain your implementation approach and key technical choices.",
                "Call out ownership, collaboration, and risk reduction where they are present in the evidence.",
                "Tie the answer back to the role's required terms without adding unsupported tools.",
            ],
            result=result,
            evidence=evidence,
            warnings=[],
        )

    def _best_evidence(
        self,
        query: str,
        evidence_units: list[EvidenceUnit],
    ) -> InterviewEvidence | None:
        if not evidence_units:
            return None

        query_vector = self.embedder.embed(query)
        query_terms = set(self._tokens(query))
        best: tuple[float, EvidenceUnit] | None = None
        unit_vectors = self.embedder.embed_many([self._search_text(unit) for unit in evidence_units])
        for unit, vector in zip(evidence_units, unit_vectors, strict=False):
            overlap = len(query_terms & set(self._tokens(self._search_text(unit))))
            semantic = self.embedder.cosine(query_vector, vector)
            score = min(1.0, semantic * 0.55 + min(overlap / 3, 1.0) * 0.45)
            if best is None or score > best[0]:
                best = (score, unit)

        if best is None or best[0] < 0.2:
            return None
        score, unit = best
        return InterviewEvidence(
            source_id=unit.id,
            source_type=unit.kind,
            text=unit.text,
            score=round(score, 3),
        )

    def _behavioral_prompts(
        self,
        jd: StructuredJobDescription,
        limit: int,
    ) -> list[str]:
        prompts: list[str] = []
        for responsibility in jd.responsibilities:
            prompts.append(f"Tell me about a time you had to {self._question_fragment(responsibility)}.")
        if any(skill.lower() in {"leadership", "mentoring"} for skill in jd.soft_skills):
            prompts.append("Tell me about a time you mentored or led another engineer.")
        if any("stakeholder" in skill.lower() or "cross-functional" in skill.lower() for skill in jd.soft_skills):
            prompts.append("Tell me about a time you aligned stakeholders or cross-functional partners.")
        prompts.extend(
            [
                "Tell me about a technically difficult problem you solved.",
                "Tell me about a time you improved reliability, performance, or maintainability.",
            ]
        )
        return self._dedupe(prompts)[:limit]

    def _technical_terms(
        self,
        jd: StructuredJobDescription,
        limit: int,
    ) -> list[str]:
        terms = [keyword.term for keyword in jd.keywords_ranked if keyword.category == "hard_skill"]
        terms.extend(jd.hard_skills)
        return self._dedupe(terms)[:limit]

    def _terms_for_prompt(self, prompt: str, jd: StructuredJobDescription) -> list[str]:
        prompt_tokens = set(self._tokens(prompt))
        terms = []
        for keyword in jd.keywords_ranked:
            if prompt_tokens & set(self._tokens(keyword.term)):
                terms.append(keyword.term)
        return self._dedupe(terms)[:5]

    def _focus_areas(self, jd: StructuredJobDescription) -> list[str]:
        terms = [keyword.term for keyword in jd.keywords_ranked[:8]]
        terms.extend(jd.hard_skills[:6])
        terms.extend(jd.soft_skills[:4])
        return self._dedupe(terms)[:10]

    def _evidence_gaps(self, questions: list[InterviewQuestion]) -> list[str]:
        gaps = []
        for question in questions:
            if question.answer_skeleton.warnings:
                gaps.extend(question.mapped_terms or [question.question])
        return self._dedupe(gaps)[:12]

    def _evidence_units(self, resume: StructuredResume) -> list[EvidenceUnit]:
        units: list[EvidenceUnit] = []
        for job_index, job in enumerate(resume.experience):
            context = " | ".join(part for part in [job.title, job.company] if part)
            for bullet in job.bullets:
                text = f"{context}: {bullet.text}" if context else bullet.text
                units.append(
                    EvidenceUnit(
                        id=bullet.id or f"experience_{job_index}",
                        kind="experience",
                        text=text,
                        tags=bullet.tags,
                        metric=bullet.metric,
                    )
                )
        for project_index, project in enumerate(resume.projects):
            context = " | ".join(
                part
                for part in [project.name, project.domain, project.description, " ".join(project.tech)]
                if part
            )
            if context:
                units.append(
                    EvidenceUnit(
                        id=project.id or f"project_{project_index}",
                        kind="project",
                        text=context,
                        tags=project.tech,
                        metric=None,
                    )
                )
            for bullet in project.bullets:
                text = f"{project.name}: {bullet.text}" if project.name else bullet.text
                units.append(
                    EvidenceUnit(
                        id=bullet.id or f"project_{project_index}_bullet",
                        kind="project",
                        text=text,
                        tags=bullet.tags + project.tech,
                        metric=bullet.metric,
                    )
                )
        return units

    def _search_text(self, unit: EvidenceUnit) -> str:
        parts = [unit.text, " ".join(unit.tags), unit.metric]
        return " | ".join(part for part in parts if part)

    def _result_from_text(self, text: str) -> str:
        metric_match = re.search(r"[^.]*\d[\d,%+.\s]*(?:%|x|users?|ms|seconds?|minutes?|hours?)?[^.]*", text, re.I)
        if metric_match:
            return f"Use the documented outcome: {metric_match.group(0).strip()}."
        return "Use the real outcome from this work; if there is no metric, describe the observable impact."

    def _question_fragment(self, responsibility: str) -> str:
        fragment = re.sub(r"^[0-9.)\s-]+", "", responsibility.strip()).rstrip(".")
        fragment = re.sub(r"^(you will|you'll|responsible for|be responsible for)\s+", "", fragment, flags=re.I)
        return fragment[:1].lower() + fragment[1:] if fragment else "handle a role responsibility"

    def _tokens(self, text: str) -> list[str]:
        return re.findall(r"[a-z0-9+#./-]+", text.lower())

    def _dedupe(self, values: list[str]) -> list[str]:
        seen: set[str] = set()
        deduped: list[str] = []
        for value in values:
            cleaned = re.sub(r"\s+", " ", value).strip()
            key = cleaned.casefold()
            if cleaned and key not in seen:
                seen.add(key)
                deduped.append(cleaned)
        return deduped
