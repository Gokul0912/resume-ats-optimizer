from __future__ import annotations

import base64
import io
import re
from dataclasses import dataclass
from pathlib import Path

from backend.app.models.schemas import ExportArtifact, ExportResult, StructuredResume
from backend.app.services.ats_rules import AtsRulesEngine


ACCENT = (20 / 255, 86 / 255, 76 / 255)
INK = (23 / 255, 33 / 255, 27 / 255)
MUTED = (86 / 255, 98 / 255, 91 / 255)
LINE = (210 / 255, 220 / 255, 214 / 255)


@dataclass(frozen=True)
class PdfStyle:
    font: str
    size: float
    color: tuple[float, float, float] = INK
    leading: float = 1.24
    bold: bool = False


class Exporter:
    def __init__(self, ats_engine: AtsRulesEngine | None = None) -> None:
        self.ats_engine = ats_engine or AtsRulesEngine()

    def export(self, resume: StructuredResume, template_name: str = "ats_single_column") -> ExportResult:
        raw_text = self._plain_text(resume)
        docx_bytes = self._build_docx(resume)
        pdf_bytes = self._build_pdf(resume)
        self_check = self.ats_engine.check(
            raw_text=raw_text,
            resume=resume,
            filename="tailored-resume.docx",
        )

        return ExportResult(
            docx=self._artifact(
                filename="tailored-resume.docx",
                mime_type=(
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                ),
                content=docx_bytes,
            ),
            pdf=self._artifact(
                filename="tailored-resume.pdf",
                mime_type="application/pdf",
                content=pdf_bytes,
            ),
            raw_text=raw_text,
            self_check=self_check,
        )

    def export_from_template(
        self,
        resume: StructuredResume,
        template_bytes: bytes,
        filename: str,
    ) -> ExportResult:
        if Path(filename).suffix.lower() != ".docx":
            return self.export(resume)

        raw_text = self._plain_text(resume)
        docx_bytes = self._build_docx_from_template(resume, template_bytes)
        pdf_bytes = self._build_pdf(resume)
        self_check = self.ats_engine.check(
            raw_text=raw_text,
            resume=resume,
            filename="tailored-resume.docx",
        )
        return ExportResult(
            docx=self._artifact(
                filename="tailored-resume.docx",
                mime_type=(
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                ),
                content=docx_bytes,
            ),
            pdf=self._artifact(
                filename="tailored-resume.pdf",
                mime_type="application/pdf",
                content=pdf_bytes,
            ),
            raw_text=raw_text,
            self_check=self_check,
        )

    def _build_docx_from_template(self, resume: StructuredResume, template_bytes: bytes) -> bytes:
        from docx import Document

        document = Document(io.BytesIO(template_bytes))
        self._apply_contact_to_template(list(document.paragraphs), resume)
        self._replace_section_content(
            list(document.paragraphs),
            {"profile", "summary"},
            [resume.summary] if resume.summary else [],
        )
        self._replace_section_content(
            list(document.paragraphs),
            {"skills", "technical skills"},
            self._skill_lines(resume.skills),
        )

        experience_lines: list[str] = []
        for item in resume.experience:
            role = self._role_line(item.title, item.company, item.start, item.end)
            if role:
                experience_lines.append(role)
            experience_lines.extend(self._clean_text(bullet.text) for bullet in item.bullets)
        self._replace_section_content(
            list(document.paragraphs),
            {"professional experience", "experience", "work experience"},
            experience_lines,
        )

        project_lines: list[str] = []
        for project in resume.projects:
            if project.name:
                project_lines.append(project.name)
            details = self._project_details(project)
            if details:
                project_lines.append(details)
            if project.description:
                project_lines.append(project.description)
            project_lines.extend(self._clean_text(bullet.text) for bullet in project.bullets)
            if project.tech:
                project_lines.append("Tech Stack: " + ", ".join(project.tech))
        self._replace_section_content(list(document.paragraphs), {"projects"}, project_lines)

        education_lines = [
            " | ".join(part for part in [item.school, item.degree, item.year] if part)
            for item in resume.education
        ]
        self._replace_section_content(list(document.paragraphs), {"education"}, education_lines)
        self._replace_section_content(
            list(document.paragraphs),
            {"certifications", "certification", "certificates"},
            resume.certifications,
        )

        output = io.BytesIO()
        document.save(output)
        return output.getvalue()

    def _build_docx(self, resume: StructuredResume) -> bytes:
        from docx import Document
        from docx.enum.section import WD_SECTION
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Inches, Pt, RGBColor

        document = Document()
        section = document.sections[0]
        section.top_margin = Inches(0.55)
        section.bottom_margin = Inches(0.55)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)

        styles = document.styles
        normal = styles["Normal"]
        normal.font.name = "Arial"
        normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
        normal.font.size = Pt(9.5)
        normal.paragraph_format.space_after = Pt(2)
        normal.paragraph_format.line_spacing = 1.05

        contact = resume.contact
        if contact.name:
            name = document.add_paragraph()
            name.alignment = WD_ALIGN_PARAGRAPH.CENTER
            name.paragraph_format.space_after = Pt(1)
            run = name.add_run(contact.name)
            run.bold = True
            run.font.name = "Arial"
            run.font.size = Pt(17)
            run.font.color.rgb = RGBColor(20, 86, 76)

        contact_parts = [part for part in [contact.email, contact.phone, contact.location] if part]
        contact_parts.extend(contact.links)
        if contact_parts:
            line = document.add_paragraph(" | ".join(contact_parts))
            line.alignment = WD_ALIGN_PARAGRAPH.CENTER
            line.paragraph_format.space_after = Pt(5)
            for run in line.runs:
                run.font.size = Pt(9)

        self._docx_rule(document)
        self._docx_section(document, "Profile", [resume.summary] if resume.summary else [])
        self._docx_section(document, "Skills", self._skill_lines(resume.skills))

        if resume.experience:
            self._docx_heading(document, "Professional Experience")
            for item in resume.experience:
                role = self._role_line(item.title, item.company, item.start, item.end)
                if role:
                    paragraph = document.add_paragraph()
                    paragraph.paragraph_format.space_before = Pt(10)
                    paragraph.paragraph_format.space_after = Pt(4)
                    paragraph.paragraph_format.keep_with_next = True
                    run = paragraph.add_run(role)
                    run.bold = True
                    run.font.size = Pt(9.7)
                for bullet in item.bullets:
                    paragraph = document.add_paragraph(style="List Bullet")
                    paragraph.paragraph_format.left_indent = Inches(0.25)
                    paragraph.paragraph_format.first_line_indent = Inches(-0.15)
                    paragraph.paragraph_format.space_after = Pt(1)
                    paragraph.add_run(self._clean_text(bullet.text))

        if resume.projects:
            self._docx_heading(document, "Projects")
            for project in resume.projects:
                if project.name:
                    paragraph = document.add_paragraph()
                    paragraph.paragraph_format.space_before = Pt(10)
                    paragraph.paragraph_format.space_after = Pt(4)
                    paragraph.paragraph_format.keep_with_next = True
                    run = paragraph.add_run(project.name)
                    run.bold = True
                details = self._project_details(project)
                if details:
                    paragraph = document.add_paragraph(details)
                    paragraph.paragraph_format.space_after = Pt(1)
                if project.description:
                    paragraph = document.add_paragraph(self._clean_text(project.description))
                    paragraph.paragraph_format.space_after = Pt(1)
                for bullet in project.bullets:
                    paragraph = document.add_paragraph(self._clean_text(bullet.text), style="List Bullet")
                    paragraph.paragraph_format.left_indent = Inches(0.25)
                    paragraph.paragraph_format.first_line_indent = Inches(-0.15)
                    paragraph.paragraph_format.space_after = Pt(1)
                if project.tech:
                    paragraph = document.add_paragraph("Tech Stack: " + ", ".join(project.tech))
                    paragraph.paragraph_format.space_after = Pt(10)

        education_lines = [
            " | ".join(part for part in [item.school, item.degree, item.year] if part)
            for item in resume.education
        ]
        self._docx_section(document, "Education", education_lines)
        self._docx_section(document, "Certifications", resume.certifications)

        output = io.BytesIO()
        document.save(output)
        return output.getvalue()

    def _build_pdf(self, resume: StructuredResume) -> bytes:
        import fitz

        document = fitz.open()
        page = document.new_page(width=612, height=792)
        x = 48.0
        y = 42.0
        width = 516.0
        bottom = 748.0

        def new_page() -> None:
            nonlocal page, y
            page = document.new_page(width=612, height=792)
            y = 42.0

        def ensure(height: float) -> None:
            if y + height > bottom:
                new_page()

        def text_block(text: str, style: PdfStyle, indent: float = 0, bullet: bool = False) -> None:
            nonlocal y
            cleaned = self._clean_text(text)
            if not cleaned:
                return
            box_width = width - indent - (12 if bullet else 0)
            lines = self._wrap(cleaned, box_width, style.size)
            line_height = style.size * style.leading
            ensure(max(line_height, len(lines) * line_height) + 2)
            if bullet:
                page.insert_text((x + indent, y), "-", fontsize=style.size, fontname=style.font, color=style.color)
                text_x = x + indent + 12
            else:
                text_x = x + indent
            for line in lines:
                page.insert_text((text_x, y), line, fontsize=style.size, fontname=style.font, color=style.color)
                y += line_height
            y += 1.5

        def block_gap(before: float = 10.0) -> None:
            nonlocal y
            ensure(before)
            y += before

        def keep_entry_with_first_line(title: str, first_line: str | None = None) -> None:
            title_height = self._pdf_text_height(title, width, 9.4)
            first_height = self._pdf_text_height(first_line or "", width - 20, 9.0) if first_line else 0
            ensure(10 + title_height + 4 + first_height + 4)

        def heading(title: str) -> None:
            nonlocal y
            ensure(24)
            y += 5
            page.insert_text((x, y), title.upper(), fontsize=9.5, fontname="helv", color=ACCENT)
            y += 3
            page.draw_line((x, y), (x + width, y), color=LINE, width=0.6)
            y += 10

        contact = resume.contact
        if contact.name:
            name_width = fitz.get_text_length(contact.name, fontname="helv", fontsize=18)
            page.insert_text(((612 - name_width) / 2, y), contact.name, fontsize=18, fontname="helv", color=ACCENT)
            y += 18
        contact_parts = [part for part in [contact.email, contact.phone, contact.location] if part]
        contact_parts.extend(contact.links)
        if contact_parts:
            contact_line = " | ".join(contact_parts)
            for line in self._wrap(contact_line, width, 8.8):
                line_width = fitz.get_text_length(line, fontname="helv", fontsize=8.8)
                page.insert_text(((612 - line_width) / 2, y), line, fontsize=8.8, fontname="helv", color=MUTED)
                y += 11
        y += 2
        page.draw_line((x, y), (x + width, y), color=LINE, width=0.8)
        y += 8

        if resume.summary:
            heading("Profile")
            text_block(resume.summary, PdfStyle("helv", 9.4))

        skill_lines = self._skill_lines(resume.skills)
        if skill_lines:
            heading("Skills")
            for line in skill_lines:
                text_block(line, PdfStyle("helv", 9.1))

        if resume.experience:
            heading("Professional Experience")
            for item in resume.experience:
                role = self._role_line(item.title, item.company, item.start, item.end)
                if role:
                    first_bullet = item.bullets[0].text if item.bullets else None
                    keep_entry_with_first_line(role, first_bullet)
                    block_gap(10)
                    text_block(role, PdfStyle("helv", 9.4, bold=True))
                    y += 4
                for bullet in item.bullets:
                    text_block(bullet.text, PdfStyle("helv", 9.0), indent=14, bullet=True)

        if resume.projects:
            heading("Projects")
            for project in resume.projects:
                if project.name:
                    first_line = project.description or (project.bullets[0].text if project.bullets else None)
                    keep_entry_with_first_line(project.name, first_line)
                    block_gap(10)
                    text_block(project.name, PdfStyle("helv", 9.4, bold=True))
                    y += 4
                details = self._project_details(project)
                if details:
                    text_block(details, PdfStyle("helv", 8.8, MUTED))
                if project.description:
                    text_block(project.description, PdfStyle("helv", 9.0))
                for bullet in project.bullets:
                    text_block(bullet.text, PdfStyle("helv", 9.0), indent=14, bullet=True)
                if project.tech:
                    text_block("Tech Stack: " + ", ".join(project.tech), PdfStyle("helv", 8.8, MUTED))
                    y += 10

        education = [
            " | ".join(part for part in [item.school, item.degree, item.year] if part)
            for item in resume.education
        ]
        if education:
            heading("Education")
            for line in education:
                text_block(line, PdfStyle("helv", 9.0))

        if resume.certifications:
            heading("Certifications")
            for line in resume.certifications:
                text_block(line, PdfStyle("helv", 9.0), indent=8, bullet=True)

        return document.tobytes(deflate=True, garbage=4)

    def _plain_text(self, resume: StructuredResume) -> str:
        lines: list[str] = []
        contact = resume.contact
        if contact.name:
            lines.append(contact.name)
        contact_parts = [part for part in [contact.email, contact.phone, contact.location] if part]
        contact_parts.extend(contact.links)
        if contact_parts:
            lines.append(" | ".join(contact_parts))

        self._text_section(lines, "Profile", [resume.summary] if resume.summary else [])
        self._text_section(lines, "Skills", self._skill_lines(resume.skills))

        if resume.experience:
            lines.extend(["", "Professional Experience"])
            for item in resume.experience:
                role = self._role_line(item.title, item.company, item.start, item.end)
                if role:
                    lines.append(role)
                lines.extend(f"- {self._clean_text(bullet.text)}" for bullet in item.bullets)

        if resume.projects:
            lines.extend(["", "Projects"])
            for project in resume.projects:
                if project.name:
                    lines.append(project.name)
                details = self._project_details(project)
                if details:
                    lines.append(details)
                if project.description:
                    lines.append(self._clean_text(project.description))
                lines.extend(f"- {self._clean_text(bullet.text)}" for bullet in project.bullets)
                if project.tech:
                    lines.append("Tech Stack: " + ", ".join(project.tech))

        education = [
            " | ".join(part for part in [item.school, item.degree, item.year] if part)
            for item in resume.education
        ]
        self._text_section(lines, "Education", education)
        self._text_section(lines, "Certifications", resume.certifications)
        return "\n".join(lines).strip()

    def _docx_section(self, document, title: str, values: list[str | None]) -> None:  # type: ignore[no-untyped-def]
        cleaned = [self._clean_text(value) for value in values if value]
        if not cleaned:
            return
        self._docx_heading(document, title)
        for value in cleaned:
            document.add_paragraph(value)

    def _docx_heading(self, document, text: str) -> None:  # type: ignore[no-untyped-def]
        from docx.shared import Pt, RGBColor

        paragraph = document.add_paragraph()
        paragraph.paragraph_format.space_before = Pt(7)
        paragraph.paragraph_format.space_after = Pt(2)
        run = paragraph.add_run(text.upper())
        run.bold = True
        run.font.size = Pt(9.5)
        run.font.color.rgb = RGBColor(20, 86, 76)

    def _docx_rule(self, document) -> None:  # type: ignore[no-untyped-def]
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        paragraph = document.add_paragraph()
        p_pr = paragraph._p.get_or_add_pPr()
        border = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "6")
        bottom.set(qn("w:space"), "1")
        bottom.set(qn("w:color"), "D2DCD6")
        border.append(bottom)
        p_pr.append(border)

    def _text_section(self, lines: list[str], title: str, values: list[str | None]) -> None:
        cleaned = [self._clean_text(value) for value in values if value]
        if not cleaned:
            return
        lines.extend(["", title])
        lines.extend(cleaned)

    def _apply_contact_to_template(self, paragraphs, resume: StructuredResume) -> None:  # type: ignore[no-untyped-def]
        contact = resume.contact
        contact_line_parts = [part for part in [contact.email, contact.phone, contact.location] if part]
        contact_line_parts.extend(contact.links)
        contact_line = " | ".join(contact_line_parts)

        for paragraph in paragraphs[:8]:
            text = paragraph.text.strip()
            if contact.name and text == contact.name:
                self._set_paragraph_text(paragraph, contact.name)
                continue
            if contact_line and (
                (contact.email and contact.email in text)
                or (contact.phone and contact.phone in text)
                or "@" in text
            ):
                self._set_paragraph_text(paragraph, contact_line)

    def _replace_section_content(
        self,
        paragraphs,
        headings: set[str],
        values: list[str | None],
    ) -> None:  # type: ignore[no-untyped-def]
        cleaned_values = [self._clean_text(value) for value in values if value and self._clean_text(value)]
        bounds = self._section_bounds(paragraphs, headings)
        if bounds is None:
            return

        start, end = bounds
        content_paragraphs = [
            paragraph
            for paragraph in paragraphs[start + 1 : end]
            if paragraph.text.strip()
        ]
        if not content_paragraphs:
            return

        for index, value in enumerate(cleaned_values):
            if index < len(content_paragraphs):
                self._set_paragraph_text(content_paragraphs[index], value)
            else:
                reference = content_paragraphs[-1]
                inserted = self._insert_paragraph_after(reference, value)
                inserted.style = reference.style
                content_paragraphs.append(inserted)

        for extra in content_paragraphs[len(cleaned_values) :]:
            self._delete_paragraph(extra)

    def _section_bounds(self, paragraphs, headings: set[str]) -> tuple[int, int] | None:  # type: ignore[no-untyped-def]
        start = None
        for index, paragraph in enumerate(paragraphs):
            normalized = self._normalize_heading(paragraph.text)
            if normalized in headings:
                start = index
                break
        if start is None:
            return None

        end = len(paragraphs)
        for index in range(start + 1, len(paragraphs)):
            normalized = self._normalize_heading(paragraphs[index].text)
            if normalized in {
                "profile",
                "summary",
                "skills",
                "technical skills",
                "professional experience",
                "experience",
                "work experience",
                "projects",
                "education",
                "certifications",
                "certification",
                "certificates",
            }:
                end = index
                break
        return start, end

    def _set_paragraph_text(self, paragraph, text: str) -> None:  # type: ignore[no-untyped-def]
        if paragraph.runs:
            paragraph.runs[0].text = text
            for run in paragraph.runs[1:]:
                run.text = ""
            return
        paragraph.add_run(text)

    def _insert_paragraph_after(self, paragraph, text: str):  # type: ignore[no-untyped-def]
        from docx.oxml import OxmlElement
        from docx.text.paragraph import Paragraph

        new_p = OxmlElement("w:p")
        paragraph._p.addnext(new_p)
        new_paragraph = Paragraph(new_p, paragraph._parent)
        new_paragraph.add_run(text)
        return new_paragraph

    def _delete_paragraph(self, paragraph) -> None:  # type: ignore[no-untyped-def]
        element = paragraph._element
        element.getparent().remove(element)
        paragraph._p = paragraph._element = None

    def _normalize_heading(self, text: str) -> str:
        return re.sub(r"[:\s]+$", "", text.strip().lower())

    def _skill_lines(self, skills: list[str]) -> list[str]:
        if not skills:
            return []
        category_lines = [skill for skill in skills if " - " in skill or ":" in skill]
        if category_lines:
            return [self._clean_text(skill) for skill in skills]
        return [", ".join(skills)]

    def _project_details(self, project) -> str | None:  # type: ignore[no-untyped-def]
        parts = []
        if getattr(project, "domain", None):
            parts.append(f"Domain: {project.domain}")
        links = []
        if getattr(project, "repo_url", None):
            links.append(f"GitHub: {project.repo_url}")
        if getattr(project, "demo_url", None):
            links.append(f"Demo: {project.demo_url}")
        if links:
            parts.append(" | ".join(links))
        return " | ".join(parts) if parts else None

    def _role_line(
        self,
        title: str | None,
        company: str | None,
        start: str | None,
        end: str | None,
    ) -> str | None:
        left = " | ".join(part for part in [title, company] if part)
        date = self._date_range(start, end)
        if left and date:
            return f"{left} | {date}"
        return left or date

    def _date_range(self, start: str | None, end: str | None) -> str | None:
        if start and end:
            return f"{start} - {end}"
        return start or end

    def _wrap(self, text: str, width: float, font_size: float) -> list[str]:
        words = self._clean_text(text).split()
        lines: list[str] = []
        current = ""
        max_chars = max(24, int(width / (font_size * 0.52)))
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

    def _pdf_text_height(self, text: str, width: float, font_size: float) -> float:
        lines = self._wrap(text, width, font_size)
        return max(font_size * 1.24, len(lines) * font_size * 1.24) + 1.5

    def _clean_text(self, text: str) -> str:
        cleaned = text.replace("—", "-").replace("–", "-").replace("•", "-")
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned

    def _artifact(self, filename: str, mime_type: str, content: bytes) -> ExportArtifact:
        return ExportArtifact(
            filename=filename,
            mime_type=mime_type,
            base64_content=base64.b64encode(content).decode("ascii"),
            size_bytes=len(content),
        )
