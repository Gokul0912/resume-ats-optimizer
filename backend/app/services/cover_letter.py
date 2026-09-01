from __future__ import annotations

import base64
import io
import re
from datetime import date

from backend.app.models.schemas import (
    CoverLetterResult,
    ExportArtifact,
    StructuredJobDescription,
    StructuredResume,
    TailoringGapEntry,
)


class CoverLetterGenerator:
    def generate(
        self,
        resume: StructuredResume,
        jd: StructuredJobDescription,
        gap_report: list[TailoringGapEntry] | None = None,
        company_name: str | None = None,
        role_title: str | None = None,
    ) -> CoverLetterResult:
        raw_text = self._plain_text(resume, jd, gap_report or [], company_name, role_title)
        return CoverLetterResult(
            docx=self._artifact(
                "cover-letter.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                self._build_docx(raw_text),
            ),
            pdf=self._artifact("cover-letter.pdf", "application/pdf", self._build_pdf(raw_text)),
            raw_text=raw_text,
        )

    def _plain_text(
        self,
        resume: StructuredResume,
        jd: StructuredJobDescription,
        gap_report: list[TailoringGapEntry],
        company_name: str | None,
        role_title: str | None,
    ) -> str:
        contact = resume.contact
        supported_terms = self._supported_terms(resume, gap_report)
        responsibilities = self._select_lines(jd.responsibilities, limit=3)
        qualifications = self._select_lines(jd.qualifications, limit=2)
        role = role_title or "the role"
        company = company_name or "your team"

        header = [part for part in [contact.name, contact.email, contact.phone, contact.location] if part]
        lines = []
        if header:
            lines.append(" | ".join(header))
            lines.append("")
        lines.extend([date.today().strftime("%B %d, %Y"), "", "Dear Hiring Team,", ""])
        lines.append(
            "I am excited to apply for "
            f"{role} at {company}. My background aligns with the role through hands-on work in "
            f"{self._join_terms(supported_terms[:10])}."
        )

        evidence = self._evidence_lines(resume, limit=3)
        if evidence:
            lines.append("")
            lines.append(
                "In recent work, I have " + self._join_sentences(evidence)
            )

        if responsibilities:
            lines.append("")
            lines.append(
                "The responsibilities that stand out to me are "
                f"{self._join_sentences(responsibilities)} My experience gives me a practical base "
                "to contribute quickly while keeping the work maintainable, measurable, and user-focused."
            )

        if qualifications:
            lines.append("")
            lines.append(
                "I also match the required qualifications around "
                f"{self._join_sentences(qualifications)}"
            )

        if supported_terms:
            lines.append("")
            lines.append(
                "Relevant skills I would bring include "
                f"{self._join_terms(supported_terms)}."
            )

        lines.extend(
            [
                "",
                "Thank you for your time and consideration. I would welcome the opportunity to discuss how my experience can support this role.",
                "",
                "Sincerely,",
                contact.name or "",
            ]
        )
        return "\n".join(line for line in lines if line is not None).strip()

    def _build_docx(self, raw_text: str) -> bytes:
        from docx import Document
        from docx.shared import Inches, Pt

        document = Document()
        section = document.sections[0]
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.85)
        section.right_margin = Inches(0.85)
        normal = document.styles["Normal"]
        normal.font.name = "Arial"
        normal.font.size = Pt(10.5)
        normal.paragraph_format.line_spacing = 1.12
        normal.paragraph_format.space_after = Pt(8)

        for block in raw_text.split("\n"):
            document.add_paragraph(block)

        output = io.BytesIO()
        document.save(output)
        return output.getvalue()

    def _build_pdf(self, raw_text: str) -> bytes:
        import fitz

        document = fitz.open()
        page = document.new_page(width=612, height=792)
        x = 58.0
        y = 58.0
        width = 496.0
        bottom = 742.0

        def new_page() -> None:
            nonlocal page, y
            page = document.new_page(width=612, height=792)
            y = 58.0

        for paragraph in raw_text.split("\n"):
            if not paragraph:
                y += 8
                continue
            for line in self._wrap(paragraph, width, 10.5):
                if y > bottom:
                    new_page()
                page.insert_text((x, y), line, fontsize=10.5, fontname="helv", color=(0.09, 0.13, 0.11))
                y += 14
            y += 5

        return document.tobytes(deflate=True, garbage=4)

    def _supported_terms(
        self,
        resume: StructuredResume,
        gap_report: list[TailoringGapEntry],
    ) -> list[str]:
        terms = [entry.term for entry in gap_report if entry.tier in {1, 2}]
        for skill in resume.skills:
            terms.extend(self._split_skill_line(skill))
        return self._dedupe([term for term in terms if term and "bubble" not in term.lower()])

    def _split_skill_line(self, skill: str) -> list[str]:
        cleaned = re.sub(r"^[A-Za-z /&]+ - ", "", skill)
        return [part.strip() for part in re.split(r",|;|\|", cleaned) if part.strip()]

    def _evidence_lines(self, resume: StructuredResume, limit: int) -> list[str]:
        lines: list[str] = []
        for job in resume.experience:
            lines.extend(bullet.text.rstrip(".") for bullet in job.bullets)
        for project in resume.projects:
            if project.description:
                lines.append(project.description.rstrip("."))
            lines.extend(bullet.text.rstrip(".") for bullet in project.bullets)
        return lines[:limit]

    def _select_lines(self, values: list[str], limit: int) -> list[str]:
        return [self._clean(value).rstrip(".") for value in values if self._clean(value)][:limit]

    def _join_terms(self, terms: list[str]) -> str:
        deduped = self._dedupe(terms)
        if not deduped:
            return "the required technical responsibilities"
        if len(deduped) == 1:
            return deduped[0]
        return ", ".join(deduped[:-1]) + f", and {deduped[-1]}"

    def _join_sentences(self, values: list[str]) -> str:
        cleaned = [self._clean(value).rstrip(".") for value in values if self._clean(value)]
        if not cleaned:
            return ""
        return "; ".join(cleaned) + "."

    def _wrap(self, text: str, width: float, font_size: float) -> list[str]:
        words = self._clean(text).split()
        max_chars = max(36, int(width / (font_size * 0.52)))
        lines: list[str] = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if len(candidate) <= max_chars:
                current = candidate
                continue
            if current:
                lines.append(current)
            current = word
        if current:
            lines.append(current)
        return lines or [""]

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

    def _artifact(self, filename: str, mime_type: str, content: bytes) -> ExportArtifact:
        return ExportArtifact(
            filename=filename,
            mime_type=mime_type,
            base64_content=base64.b64encode(content).decode("ascii"),
            size_bytes=len(content),
        )
