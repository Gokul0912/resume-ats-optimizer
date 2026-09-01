from __future__ import annotations

import io
import re
import uuid
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from backend.app.models.schemas import (
    ContactInfo,
    EducationItem,
    ExperienceItem,
    ParseWarning,
    ParseWarningLevel,
    ProjectItem,
    ResumeBullet,
    ResumeParseResult,
    StructuredResume,
)


class UnsupportedResumeFormatError(ValueError):
    pass


SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "summary": ("summary", "professional summary", "profile", "objective"),
    "skills": ("skills", "technical skills", "core skills", "technologies", "competencies"),
    "experience": (
        "experience",
        "professional experience",
        "work experience",
        "employment",
        "employment history",
        "work history",
    ),
    "projects": ("projects", "selected projects", "technical projects"),
    "education": ("education", "academic background"),
    "certifications": ("certifications", "certification", "certificates", "licenses", "credentials"),
}

DATE_PATTERN = re.compile(
    r"(?P<start>(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+)?\d{4}"
    r"|(?:0?[1-9]|1[0-2])/\d{4})"
    r"\s*(?:-|–|—|to)\s*"
    r"(?P<end>present|current|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)"
    r"[a-z]*\.?\s+\d{4}|(?:0?[1-9]|1[0-2])/\d{4}|\d{4})",
    re.IGNORECASE,
)
EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_PATTERN = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
LINK_PATTERN = re.compile(r"\b(?:https?://|www\.|linkedin\.com|github\.com)[^\s,;]+", re.I)
METRIC_PATTERN = re.compile(r"(\d+%|\$\s?\d|\d+\s?(?:x|k|m|b|\+)|\b\d{2,}\b)", re.I)
BULLET_PREFIX_PATTERN = re.compile(r"^\s*(?:[•\-*‣▪◦]|\d+[.)])\s+")


@dataclass(frozen=True)
class SegmentedSections:
    sections: dict[str, list[str]]
    recognized_headers: int


class ResumeParser:
    def parse_bytes(self, content: bytes, filename: str) -> ResumeParseResult:
        suffix = Path(filename).suffix.lower()
        warnings: list[ParseWarning] = []

        if suffix == ".txt" or not suffix:
            raw_text = content.decode("utf-8", errors="replace")
        elif suffix == ".docx":
            raw_text = self._extract_docx_text(content, warnings)
        elif suffix == ".pdf":
            raw_text = self._extract_pdf_text(content, warnings)
        else:
            raise UnsupportedResumeFormatError(
                "Unsupported resume format. Upload a .pdf, .docx, or .txt file."
            )

        return self.parse_text(raw_text, warnings=warnings)

    def parse_text(
        self, raw_text: str, warnings: list[ParseWarning] | None = None
    ) -> ResumeParseResult:
        warnings = list(warnings or [])
        normalized_lines = self._normalize_lines(raw_text)

        if not normalized_lines:
            warnings.append(
                ParseWarning(
                    code="empty_text",
                    message="No selectable text was found. This may be a scanned resume.",
                    level=ParseWarningLevel.hard_warning,
                )
            )

        segmented = self._segment_sections(normalized_lines)
        structured = StructuredResume(
            contact=self._parse_contact(normalized_lines),
            summary=self._parse_summary(segmented.sections.get("summary", [])),
            skills=self._parse_skills(segmented.sections.get("skills", [])),
            experience=self._parse_experience(segmented.sections.get("experience", [])),
            projects=self._parse_projects(segmented.sections.get("projects", [])),
            education=self._parse_education(segmented.sections.get("education", [])),
            certifications=self._parse_certifications(
                segmented.sections.get("certifications", [])
            ),
        )

        confidence = self._confidence(segmented, structured)
        if confidence < 0.55:
            warnings.append(
                ParseWarning(
                    code="low_parse_confidence",
                    message=(
                        "Few standard resume sections were detected. Review the parsed output "
                        "before using it for matching."
                    ),
                )
            )

        return ResumeParseResult(
            raw_text="\n".join(normalized_lines),
            structured=structured,
            parse_confidence=confidence,
            warnings=warnings,
        )

    def _extract_docx_text(self, content: bytes, warnings: list[ParseWarning]) -> str:
        try:
            from docx import Document
        except ImportError as exc:
            raise UnsupportedResumeFormatError("Install python-docx to parse DOCX resumes.") from exc

        document = Document(io.BytesIO(content))
        lines: list[str] = [paragraph.text for paragraph in document.paragraphs]

        if document.tables:
            warnings.append(
                ParseWarning(
                    code="docx_tables_detected",
                    message="This DOCX contains tables, which may be unreliable in ATS parsing.",
                )
            )
            for table in document.tables:
                for row in table.rows:
                    lines.append(" | ".join(cell.text.strip() for cell in row.cells))

        for section in document.sections:
            if section.header.paragraphs and any(p.text.strip() for p in section.header.paragraphs):
                warnings.append(
                    ParseWarning(
                        code="header_text_detected",
                        message="Contact details in headers can be skipped by some ATS parsers.",
                    )
                )
            if section.footer.paragraphs and any(p.text.strip() for p in section.footer.paragraphs):
                warnings.append(
                    ParseWarning(
                        code="footer_text_detected",
                        message="Footer text can be skipped by some ATS parsers.",
                    )
                )

        if document.inline_shapes:
            warnings.append(
                ParseWarning(
                    code="embedded_images_detected",
                    message="Embedded images may contain text that ATS systems cannot read.",
                )
            )

        return "\n".join(lines)

    def _extract_pdf_text(self, content: bytes, warnings: list[ParseWarning]) -> str:
        try:
            import pdfplumber
        except ImportError as exc:
            raise UnsupportedResumeFormatError("Install pdfplumber to parse PDF resumes.") from exc

        text_parts: list[str] = []
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text(x_tolerance=1, y_tolerance=3) or ""
                text_parts.append(page_text)

        raw_text = "\n".join(text_parts).strip()
        if raw_text:
            return raw_text

        warnings.append(
            ParseWarning(
                code="scanned_pdf",
                message="No selectable text was found. This PDF may be scanned or image-only.",
                level=ParseWarningLevel.hard_warning,
            )
        )
        return ""

    def _normalize_lines(self, raw_text: str) -> list[str]:
        return [
            re.sub(r"\s+", " ", line).strip()
            for line in raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
            if line.strip()
        ]

    def _segment_sections(self, lines: list[str]) -> SegmentedSections:
        sections: dict[str, list[str]] = defaultdict(list)
        current = "unknown"
        recognized_headers = 0

        for line in lines:
            section = self._match_section_header(line)
            if section:
                current = section
                recognized_headers += 1
                continue
            sections[current].append(line)

        return SegmentedSections(sections=dict(sections), recognized_headers=recognized_headers)

    def _match_section_header(self, line: str) -> str | None:
        candidate = re.sub(r"[:\-\s]+$", "", line.lower()).strip()
        if len(candidate) > 40:
            return None

        for section, aliases in SECTION_ALIASES.items():
            if candidate in aliases:
                return section
        return None

    def _parse_contact(self, lines: list[str]) -> ContactInfo:
        top_lines = lines[:8]
        top_text = " ".join(top_lines)
        email = self._first_match(EMAIL_PATTERN, top_text)
        phone = self._extract_phone(top_lines)
        links = [match.group(0).rstrip(".,") for match in LINK_PATTERN.finditer(top_text)]
        name = next(
            (
                line
                for line in top_lines[:3]
                if not EMAIL_PATTERN.search(line)
                and not PHONE_PATTERN.search(line)
                and not LINK_PATTERN.search(line)
                and len(line.split()) <= 5
            ),
            None,
        )
        location = self._extract_location(top_lines, email, phone)
        return ContactInfo(name=name, email=email, phone=phone, location=location, links=links)

    def _parse_summary(self, lines: list[str]) -> str | None:
        return " ".join(lines).strip() or None

    def _parse_skills(self, lines: list[str]) -> list[str]:
        skills: list[str] = []
        for line in lines:
            cleaned = BULLET_PREFIX_PATTERN.sub("", line)
            parts = re.split(r",|;|\|| / | • ", cleaned)
            for part in parts:
                skill = part.strip(" .")
                if 1 < len(skill) <= 50:
                    skills.append(skill)
        return self._dedupe(skills)

    def _parse_experience(self, lines: list[str]) -> list[ExperienceItem]:
        jobs: list[ExperienceItem] = []
        current: ExperienceItem | None = None

        for line in lines:
            if self._is_bullet(line):
                if current is None:
                    current = ExperienceItem()
                current.bullets.append(self._make_bullet(line))
                continue

            if DATE_PATTERN.search(line) or self._looks_like_job_header(line, current):
                if current and (current.title or current.company or current.bullets):
                    jobs.append(current)
                current = self._parse_job_header(line)
                continue

            if current is None:
                current = ExperienceItem()

            if not current.title:
                current.title = line
            elif not current.company:
                current.company = line
            else:
                current.bullets.append(self._make_bullet(line))

        if current and (current.title or current.company or current.bullets):
            jobs.append(current)
        return jobs

    def _parse_projects(self, lines: list[str]) -> list[ProjectItem]:
        projects: list[ProjectItem] = []
        current: ProjectItem | None = None

        for line in lines:
            clean_line = BULLET_PREFIX_PATTERN.sub("", line).strip()
            if clean_line.lower().startswith("tech stack:"):
                if current is None:
                    current = ProjectItem()
                current.tech = [
                    item.strip()
                    for item in re.split(r",|\|", clean_line.split(":", 1)[1])
                    if item.strip()
                ]
                projects.append(current)
                current = None
                continue

            looks_like_title = len(clean_line) <= 70 and not clean_line.endswith(".")
            if current is None:
                current = ProjectItem(name=clean_line)
                continue

            if looks_like_title and (current.bullets or current.description or current.tech):
                projects.append(current)
                current = ProjectItem(name=clean_line)
                continue

            split_bullets = [part.strip() for part in re.split(r"•", clean_line) if part.strip()]
            for part in split_bullets:
                current.bullets.append(self._make_bullet(part))

        if current and (current.name or current.bullets):
            projects.append(current)
        return projects

    def _parse_education(self, lines: list[str]) -> list[EducationItem]:
        education: list[EducationItem] = []
        for line in lines:
            year_match = re.search(r"\b(?:19|20)\d{2}\b", line)
            parts = [part.strip() for part in re.split(r"\||,| - ", line) if part.strip()]
            education.append(
                EducationItem(
                    school=parts[0] if parts else line,
                    degree=parts[1] if len(parts) > 1 else None,
                    year=year_match.group(0) if year_match else None,
                )
            )
        return education

    def _parse_certifications(self, lines: list[str]) -> list[str]:
        return self._dedupe([BULLET_PREFIX_PATTERN.sub("", line).strip() for line in lines])

    def _is_bullet(self, line: str) -> bool:
        return bool(BULLET_PREFIX_PATTERN.match(line))

    def _make_bullet(self, line: str) -> ResumeBullet:
        text = BULLET_PREFIX_PATTERN.sub("", line).strip()
        verb = text.split(" ", 1)[0].strip(".,;:") if text else None
        return ResumeBullet(
            id=f"b_{uuid.uuid4().hex[:10]}",
            text=text,
            verb=verb,
            has_metric=bool(METRIC_PATTERN.search(text)),
        )

    def _looks_like_job_header(self, line: str, current: ExperienceItem | None = None) -> bool:
        if current and (current.title or current.company):
            return False
        if len(line) > 110:
            return False
        return any(separator in line for separator in (" | ", " - ", " at ", ", "))

    def _parse_job_header(self, line: str) -> ExperienceItem:
        date_match = DATE_PATTERN.search(line)
        start = date_match.group("start") if date_match else None
        end = date_match.group("end") if date_match else None
        without_dates = DATE_PATTERN.sub("", line).strip(" ,-|")

        pipe_parts = [part.strip(" ,-|") for part in without_dates.split(" | ") if part.strip(" ,-|")]
        if pipe_parts and "," in pipe_parts[0]:
            without_dates = pipe_parts[0]

        for separator in (" | ", " - ", " at ", ", "):
            if separator in without_dates:
                left, right = [part.strip() for part in without_dates.split(separator, 1)]
                return ExperienceItem(title=left or None, company=right or None, start=start, end=end)

        return ExperienceItem(title=without_dates or None, start=start, end=end)

    def _extract_phone(self, top_lines: list[str]) -> str | None:
        digit_sequence = re.search(r"(?<!\d)(?:\+?\d{10,13})(?!\d)", " ".join(top_lines))
        if digit_sequence:
            return digit_sequence.group(0)
        for line in top_lines:
            for part in re.split(r"\s{2,}|\t|\||,", line):
                if any(char.isalpha() for char in part):
                    continue
                digits = re.sub(r"\D", "", part)
                if 10 <= len(digits) <= 13:
                    return part.strip()
        return self._first_match(PHONE_PATTERN, " ".join(top_lines))

    def _extract_location(
        self,
        top_lines: list[str],
        email: str | None,
        phone: str | None,
    ) -> str | None:
        for line in top_lines[:4]:
            if email and email in line:
                remainder = line.replace(email, "")
                if phone:
                    remainder = remainder.replace(phone, "")
                parts = [
                    part.strip(" \t|,")
                    for part in re.split(r"\s{2,}|\t|\|", remainder)
                    if part.strip(" \t|,")
                ]
                location_parts = [part for part in parts if not PHONE_PATTERN.search(part)]
                if location_parts:
                    return location_parts[-1]
        return None

    def _confidence(self, segmented: SegmentedSections, structured: StructuredResume) -> float:
        score = 0.25
        score += min(segmented.recognized_headers, 5) * 0.1
        if structured.contact.email:
            score += 0.1
        if structured.skills:
            score += 0.1
        if structured.experience:
            score += 0.2
        if structured.education:
            score += 0.1
        return min(score, 1.0)

    def _first_match(self, pattern: re.Pattern[str], text: str) -> str | None:
        match = pattern.search(text)
        return match.group(0).strip() if match else None

    def _dedupe(self, values: list[str]) -> list[str]:
        seen: set[str] = set()
        deduped: list[str] = []
        for value in values:
            key = value.lower()
            if key not in seen:
                seen.add(key)
                deduped.append(value)
        return deduped
