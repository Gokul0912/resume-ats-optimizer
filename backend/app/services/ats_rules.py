from __future__ import annotations

import re
from pathlib import Path

from backend.app.models.schemas import (
    AtsCheckResult,
    AtsRuleCheck,
    AtsRuleStatus,
    ParseWarning,
    StructuredResume,
)


STANDARD_SECTIONS = {
    "summary",
    "professional summary",
    "skills",
    "technical skills",
    "experience",
    "professional experience",
    "work experience",
    "projects",
    "education",
    "certifications",
}

DECORATIVE_FONT_HINTS = {"script", "pacifico", "lobster", "cursive", "comic sans"}
DATE_PATTERN = re.compile(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)?\.?\s*\d{4}\b", re.I)
EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_PATTERN = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")


class AtsRulesEngine:
    def check(
        self,
        raw_text: str = "",
        resume: StructuredResume | None = None,
        parser_warnings: list[ParseWarning] | None = None,
        filename: str | None = None,
    ) -> AtsCheckResult:
        warnings = parser_warnings or []
        checks = [
            self._file_format(filename),
            self._selectable_text(raw_text),
            self._contact_info(raw_text, resume),
            self._standard_sections(raw_text, resume),
            self._tables_or_headers(warnings),
            self._images(warnings),
            self._date_consistency(raw_text, resume),
            self._length(raw_text),
            self._decorative_fonts(raw_text),
        ]

        failed_count = sum(check.status == AtsRuleStatus.failed for check in checks)
        warning_count = sum(check.status == AtsRuleStatus.warning for check in checks)
        score = max(0.0, 1.0 - (failed_count * 0.18) - (warning_count * 0.07))

        return AtsCheckResult(
            checks=checks,
            format_compliance_score=round(score, 3),
            failed_count=failed_count,
            warning_count=warning_count,
        )

    def _file_format(self, filename: str | None) -> AtsRuleCheck:
        if not filename:
            return self._check(
                "file_format",
                "File format",
                AtsRuleStatus.warning,
                "No filename was provided, so file type could not be verified.",
                "Use DOCX for the safest ATS parsing path, or a selectable-text PDF when required.",
            )

        suffix = Path(filename).suffix.lower()
        if suffix in {".docx", ".pdf", ".txt"}:
            return self._check(
                "file_format",
                "File format",
                AtsRuleStatus.passed,
                f"{suffix} is supported by this parser.",
            )
        return self._check(
            "file_format",
            "File format",
            AtsRuleStatus.failed,
            f"{suffix or 'Unknown'} is not an ATS-safe resume format.",
            "Export as DOCX or a selectable-text PDF.",
        )

    def _selectable_text(self, raw_text: str) -> AtsRuleCheck:
        if len(raw_text.strip()) >= 50:
            return self._check(
                "selectable_text",
                "Selectable text",
                AtsRuleStatus.passed,
                "Resume text is available for parsing.",
            )
        return self._check(
            "selectable_text",
            "Selectable text",
            AtsRuleStatus.failed,
            "Very little selectable text was found.",
            "Avoid image-only or scanned resumes. Use real text in DOCX or PDF exports.",
        )

    def _contact_info(self, raw_text: str, resume: StructuredResume | None) -> AtsRuleCheck:
        top_text = "\n".join(raw_text.splitlines()[:8])
        has_email = bool((resume and resume.contact.email) or EMAIL_PATTERN.search(top_text))
        has_phone = bool((resume and resume.contact.phone) or PHONE_PATTERN.search(top_text))

        if has_email and has_phone:
            return self._check(
                "contact_info",
                "Contact info",
                AtsRuleStatus.passed,
                "Email and phone are present near the top of the resume.",
            )
        return self._check(
            "contact_info",
            "Contact info",
            AtsRuleStatus.failed,
            "Email or phone number is missing from the top of the resume.",
            "Put plain-text email and phone in the document body, not only in a header/footer.",
        )

    def _standard_sections(self, raw_text: str, resume: StructuredResume | None) -> AtsRuleCheck:
        found_sections = set()
        for line in raw_text.splitlines():
            normalized = line.strip().lower().rstrip(":")
            if normalized in STANDARD_SECTIONS:
                found_sections.add(normalized)

        structured_count = 0
        if resume:
            structured_count += bool(resume.skills)
            structured_count += bool(resume.experience)
            structured_count += bool(resume.education)
            structured_count += bool(resume.summary)

        if len(found_sections) >= 3 or structured_count >= 3:
            return self._check(
                "standard_sections",
                "Standard sections",
                AtsRuleStatus.passed,
                "Standard resume sections were detected.",
            )
        return self._check(
            "standard_sections",
            "Standard sections",
            AtsRuleStatus.warning,
            "Few standard ATS-recognized section titles were detected.",
            "Use clear headings such as Summary, Skills, Experience, Projects, Education.",
        )

    def _tables_or_headers(self, warnings: list[ParseWarning]) -> AtsRuleCheck:
        risky_codes = {"docx_tables_detected", "header_text_detected", "footer_text_detected"}
        found = [warning.code for warning in warnings if warning.code in risky_codes]
        if not found:
            return self._check(
                "layout_risk",
                "Tables and headers",
                AtsRuleStatus.passed,
                "No parser-visible table, header, or footer risk was reported.",
            )
        return self._check(
            "layout_risk",
            "Tables and headers",
            AtsRuleStatus.warning,
            f"Potential ATS layout risks detected: {', '.join(found)}.",
            "Keep resume content in a single-column body layout without tables or header-only contact info.",
        )

    def _images(self, warnings: list[ParseWarning]) -> AtsRuleCheck:
        found = any(
            warning.code in {"embedded_images_detected", "scanned_pdf"} for warning in warnings
        )
        if not found:
            return self._check(
                "image_text",
                "Images containing text",
                AtsRuleStatus.passed,
                "No image-only text risk was reported.",
            )
        return self._check(
            "image_text",
            "Images containing text",
            AtsRuleStatus.failed,
            "The parser reported embedded images or scanned PDF text risk.",
            "Do not put resume content in screenshots, icons, charts, or scanned pages.",
        )

    def _date_consistency(self, raw_text: str, resume: StructuredResume | None) -> AtsRuleCheck:
        date_hits = DATE_PATTERN.findall(raw_text)
        structured_dates = []
        if resume:
            for job in resume.experience:
                structured_dates.extend(date for date in (job.start, job.end) if date)

        total_dates = len(date_hits) + len(structured_dates)
        if total_dates >= 2:
            return self._check(
                "date_consistency",
                "Date consistency",
                AtsRuleStatus.passed,
                "Date ranges are detectable.",
            )
        return self._check(
            "date_consistency",
            "Date consistency",
            AtsRuleStatus.warning,
            "Few recognizable dates were found.",
            "Use consistent dates such as Jan 2022 - Present or 01/2022 - Present.",
        )

    def _length(self, raw_text: str) -> AtsRuleCheck:
        word_count = len(re.findall(r"\b\w+\b", raw_text))
        if 250 <= word_count <= 1200:
            return self._check(
                "length",
                "Resume length",
                AtsRuleStatus.passed,
                f"Resume length is in a practical range at about {word_count} words.",
            )
        if word_count < 250:
            return self._check(
                "length",
                "Resume length",
                AtsRuleStatus.warning,
                f"Resume appears short at about {word_count} words.",
                "Make sure key experience, skills, projects, and education are represented.",
            )
        return self._check(
            "length",
            "Resume length",
            AtsRuleStatus.warning,
            f"Resume appears long at about {word_count} words.",
            "Tighten bullets and prioritize role-relevant experience.",
        )

    def _decorative_fonts(self, raw_text: str) -> AtsRuleCheck:
        lower_text = raw_text.lower()
        found = [font for font in DECORATIVE_FONT_HINTS if font in lower_text]
        if not found:
            return self._check(
                "font_risk",
                "Font risk",
                AtsRuleStatus.passed,
                "No decorative font hints were found in extracted text.",
            )
        return self._check(
            "font_risk",
            "Font risk",
            AtsRuleStatus.warning,
            f"Possible decorative font reference found: {', '.join(found)}.",
            "Use standard readable fonts such as Calibri, Arial, Aptos, or Times New Roman.",
        )

    def _check(
        self,
        code: str,
        title: str,
        status: AtsRuleStatus,
        message: str,
        suggestion: str | None = None,
    ) -> AtsRuleCheck:
        return AtsRuleCheck(
            code=code,
            title=title,
            status=status,
            message=message,
            suggestion=suggestion,
        )
