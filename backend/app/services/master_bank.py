from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from backend.app.models.schemas import (
    EducationItem,
    ExperienceItem,
    MasterResumeBank,
    ProjectItem,
    ResumeBullet,
    StructuredResume,
)


class MasterBankStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = Lock()

    def load(self) -> MasterResumeBank:
        with self._lock:
            return self._load_unlocked()

    def save(self, bank: MasterResumeBank) -> MasterResumeBank:
        with self._lock:
            return self._save_unlocked(self._normalize_bank(bank))

    def import_resume(self, resume: StructuredResume, merge: bool = True) -> MasterResumeBank:
        with self._lock:
            current = self._load_unlocked() if merge else MasterResumeBank()
            merged = self._merge_resume(current, resume)
            return self._save_unlocked(self._normalize_bank(merged))

    def add_project(self, project: ProjectItem) -> MasterResumeBank:
        with self._lock:
            bank = self._load_unlocked()
            normalized_project = self._normalize_project(project)
            project_key = self._project_key(normalized_project)
            bank.projects = self._merge_projects(bank.projects, [normalized_project])
            return self._save_unlocked(self._normalize_bank(bank))

    def delete_project(self, project_id: str) -> MasterResumeBank:
        with self._lock:
            bank = self._load_unlocked()
            bank.projects = [
                project
                for project in bank.projects
                if (project.id or self._slug(project.name or "")) != project_id
            ]
            return self._save_unlocked(self._normalize_bank(bank))

    def to_structured_resume(self, bank: MasterResumeBank | None = None) -> StructuredResume:
        source = bank or self.load()
        return StructuredResume(
            skills=self._flatten_skills(source.skills),
            experience=source.experience,
            projects=source.projects,
            education=source.education,
            certifications=source.certifications,
        )

    def _load_unlocked(self) -> MasterResumeBank:
        if not self.path.exists():
            return MasterResumeBank()
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Master bank file is not valid JSON: {self.path}") from exc
        return self._normalize_bank(MasterResumeBank.model_validate(payload))

    def _save_unlocked(self, bank: MasterResumeBank) -> MasterResumeBank:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        bank.updated_at = datetime.now(UTC)
        tmp_path = self.path.with_suffix(f"{self.path.suffix}.tmp")
        tmp_path.write_text(
            json.dumps(bank.model_dump(mode="json"), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        tmp_path.replace(self.path)
        return bank

    def _merge_resume(self, bank: MasterResumeBank, resume: StructuredResume) -> MasterResumeBank:
        next_bank = deepcopy(bank)
        self._merge_skills(next_bank, resume.skills)
        next_bank.experience = self._merge_experience(next_bank.experience, resume.experience)
        next_bank.projects = self._merge_projects(next_bank.projects, resume.projects)
        next_bank.education = self._merge_education(next_bank.education, resume.education)
        next_bank.certifications = self._dedupe(next_bank.certifications + resume.certifications)
        return next_bank

    def _merge_skills(self, bank: MasterResumeBank, skills: list[str]) -> None:
        for skill in skills:
            category = self._skill_category(skill)
            values = bank.skills.setdefault(category, [])
            for part in self._split_skill_line(skill):
                if part.casefold() not in {value.casefold() for value in values}:
                    values.append(part)

    def _merge_experience(
        self,
        existing: list[ExperienceItem],
        incoming: list[ExperienceItem],
    ) -> list[ExperienceItem]:
        by_key = {self._experience_key(item): deepcopy(item) for item in existing}
        for item in incoming:
            normalized = self._normalize_experience(item)
            key = self._experience_key(normalized)
            if key not in by_key:
                by_key[key] = normalized
                continue
            by_key[key].bullets = self._merge_bullets(by_key[key].bullets, normalized.bullets)
        return list(by_key.values())

    def _merge_projects(
        self,
        existing: list[ProjectItem],
        incoming: list[ProjectItem],
    ) -> list[ProjectItem]:
        by_key = {self._project_key(item): deepcopy(item) for item in existing}
        for item in incoming:
            normalized = self._normalize_project(item)
            key = self._project_key(normalized)
            if key not in by_key:
                by_key[key] = normalized
                continue
            current = by_key[key]
            current.description = current.description or normalized.description
            current.domain = current.domain or normalized.domain
            current.repo_url = current.repo_url or normalized.repo_url
            current.demo_url = current.demo_url or normalized.demo_url
            current.tech = self._dedupe(current.tech + normalized.tech)
            current.bullets = self._merge_bullets(current.bullets, normalized.bullets)
        return list(by_key.values())

    def _merge_education(
        self,
        existing: list[EducationItem],
        incoming: list[EducationItem],
    ) -> list[EducationItem]:
        by_key = {self._education_key(item): deepcopy(item) for item in existing}
        for item in incoming:
            by_key.setdefault(self._education_key(item), item)
        return list(by_key.values())

    def _normalize_bank(self, bank: MasterResumeBank) -> MasterResumeBank:
        normalized = deepcopy(bank)
        for key, values in list(normalized.skills.items()):
            normalized.skills[key] = self._dedupe([value.strip() for value in values if value.strip()])
        normalized.experience = [self._normalize_experience(item) for item in normalized.experience]
        normalized.projects = [self._normalize_project(item) for item in normalized.projects]
        normalized.certifications = self._dedupe(normalized.certifications)
        normalized.source_notes = self._dedupe(normalized.source_notes)
        return normalized

    def _normalize_experience(self, item: ExperienceItem) -> ExperienceItem:
        normalized = deepcopy(item)
        normalized.bullets = [
            self._normalize_bullet(bullet, f"exp_{index}")
            for index, bullet in enumerate(normalized.bullets)
            if bullet.text.strip()
        ]
        return normalized

    def _normalize_project(self, project: ProjectItem) -> ProjectItem:
        normalized = deepcopy(project)
        normalized.id = normalized.id or self._slug(normalized.name or normalized.description or "project")
        normalized.tech = self._dedupe(normalized.tech)
        normalized.bullets = [
            self._normalize_bullet(bullet, f"{normalized.id}_bullet_{index}")
            for index, bullet in enumerate(normalized.bullets)
            if bullet.text.strip()
        ]
        return normalized

    def _normalize_bullet(self, bullet: ResumeBullet, fallback_id: str) -> ResumeBullet:
        normalized = deepcopy(bullet)
        normalized.id = normalized.id or fallback_id
        normalized.text = self._clean(normalized.text)
        normalized.has_metric = normalized.has_metric or bool(re.search(r"\d", normalized.text))
        normalized.metric = normalized.metric or self._extract_metric(normalized.text)
        normalized.tags = self._dedupe(normalized.tags + self._extract_tags(normalized.text))
        return normalized

    def _merge_bullets(
        self,
        existing: list[ResumeBullet],
        incoming: list[ResumeBullet],
    ) -> list[ResumeBullet]:
        by_text = {self._clean(bullet.text).casefold(): deepcopy(bullet) for bullet in existing}
        for bullet in incoming:
            normalized = self._normalize_bullet(bullet, bullet.id)
            key = self._clean(normalized.text).casefold()
            if key not in by_text:
                by_text[key] = normalized
                continue
            current = by_text[key]
            current.tags = self._dedupe(current.tags + normalized.tags)
            current.metric = current.metric or normalized.metric
            current.has_metric = current.has_metric or normalized.has_metric
        return list(by_text.values())

    def _extract_tags(self, text: str) -> list[str]:
        words = re.findall(r"[A-Za-z][A-Za-z0-9+#./-]{1,}", text)
        tags = [
            word.strip(".,;:").lower()
            for word in words
            if len(word) > 2 and word.lower() not in _TAG_STOPWORDS
        ]
        return self._dedupe(tags)[:12]

    def _extract_metric(self, text: str) -> str | None:
        match = re.search(r"[^.]*\d[\d,%+.\s]*(?:%|x|users?|ms|seconds?|minutes?|hours?)?[^.]*", text, re.I)
        return self._clean(match.group(0)) if match else None

    def _flatten_skills(self, skills: dict[str, list[str]]) -> list[str]:
        ordered_categories = ["languages", "frameworks", "tools", "domains", "soft_skills"]
        flattened: list[str] = []
        for category in ordered_categories:
            flattened.extend(skills.get(category, []))
        for category, values in skills.items():
            if category not in ordered_categories:
                flattened.extend(values)
        return self._dedupe(flattened)

    def _split_skill_line(self, skill: str) -> list[str]:
        cleaned = re.sub(r"^[A-Za-z /&]+ - ", "", skill)
        return [part.strip() for part in re.split(r",|;|\|", cleaned) if part.strip()]

    def _skill_category(self, skill: str) -> str:
        lower = skill.lower()
        if any(term in lower for term in ("python", "java", "typescript", "javascript", "sql", "html", "css")):
            return "languages"
        if any(term in lower for term in ("react", "next", "django", "fastapi", "spring", "vue")):
            return "frameworks"
        if any(term in lower for term in ("leadership", "communication", "collaboration", "ownership")):
            return "soft_skills"
        if any(term in lower for term in ("e-commerce", "ai", "rag", "llm", "shopify", "seo")):
            return "domains"
        return "tools"

    def _experience_key(self, item: ExperienceItem) -> str:
        return self._slug("|".join(part or "" for part in [item.company, item.title, item.start, item.end]))

    def _project_key(self, project: ProjectItem) -> str:
        return (project.id or self._slug(project.name or project.description or "project")).casefold()

    def _education_key(self, item: EducationItem) -> str:
        return self._slug("|".join(part or "" for part in [item.school, item.degree, item.year]))

    def _slug(self, value: str) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
        return slug or "item"

    def _clean(self, value: str) -> str:
        return re.sub(r"\s+", " ", value).strip()

    def _dedupe(self, values: list[str]) -> list[str]:
        seen: set[str] = set()
        deduped: list[str] = []
        for value in values:
            cleaned = self._clean(value)
            key = cleaned.casefold()
            if not cleaned or key in seen:
                continue
            seen.add(key)
            deduped.append(cleaned)
        return deduped


_TAG_STOPWORDS = {
    "and",
    "are",
    "for",
    "from",
    "into",
    "the",
    "this",
    "that",
    "using",
    "with",
}
