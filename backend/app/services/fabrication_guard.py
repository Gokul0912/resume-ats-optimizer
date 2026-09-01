from __future__ import annotations

import re

from backend.app.models.schemas import (
    FabricationCheckResult,
    FabricationFinding,
    FabricationSeverity,
)


TOKEN_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9+#./-]*[A-Za-z0-9+#/-]?")
NUMBER_PATTERN = re.compile(
    r"(?:\d[\d,]*(?:\.\d+)?%|\$\s?\d[\d,.]*|\b\d[\d,]*(?:\.\d+)?x\b|\b\d[\d,]*\+?\b)",
    re.I,
)

COMMON_WORDS = {
    "a",
    "an",
    "and",
    "as",
    "by",
    "for",
    "from",
    "in",
    "into",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
    "using",
    "built",
    "build",
    "created",
    "designed",
    "developed",
    "delivered",
    "improved",
    "optimized",
    "managed",
    "led",
    "owned",
    "implemented",
    "supported",
    "maintained",
    "reduced",
    "increased",
    "enhanced",
    "reliable",
    "scalable",
    "production",
    "internal",
    "external",
    "customer",
    "client",
    "team",
    "service",
    "services",
    "system",
    "systems",
    "application",
    "applications",
}


class FabricationGuard:
    def check(
        self,
        source_text: str,
        rewritten_text: str,
        allowed_terms: list[str] | None = None,
    ) -> FabricationCheckResult:
        allowed = {self._normalize(term) for term in allowed_terms or [] if self._normalize(term)}
        source_terms = self._meaningful_terms(source_text) | allowed
        rewritten_terms = self._meaningful_terms(rewritten_text)
        added_terms = sorted(term for term in rewritten_terms - source_terms if term)

        findings: list[FabricationFinding] = []
        for number in self._new_numbers(source_text, rewritten_text):
            findings.append(
                FabricationFinding(
                    term=number,
                    severity=FabricationSeverity.hard_warning,
                    message=(
                        f"New metric or number '{number}' was introduced. Confirm it is true "
                        "or remove it."
                    ),
                )
            )

        for term in added_terms:
            findings.append(
                FabricationFinding(
                    term=term,
                    severity=self._severity(term),
                    message=f"'{term}' appears in the rewrite but not in the source text.",
                )
            )

        return FabricationCheckResult(
            safe=not any(finding.severity == FabricationSeverity.hard_warning for finding in findings),
            findings=findings,
            added_terms=added_terms,
        )

    def _meaningful_terms(self, text: str) -> set[str]:
        terms: set[str] = set()
        tokens = [self._normalize(token) for token in TOKEN_PATTERN.findall(text)]
        tokens = [token for token in tokens if self._is_meaningful(token)]
        terms.update(tokens)
        return terms

    def _new_numbers(self, source_text: str, rewritten_text: str) -> list[str]:
        source_numbers = {match.group(0).replace(" ", "") for match in NUMBER_PATTERN.finditer(source_text)}
        rewritten_numbers = [
            match.group(0)
            for match in NUMBER_PATTERN.finditer(rewritten_text)
            if match.group(0).replace(" ", "") not in source_numbers
        ]
        return sorted(set(rewritten_numbers))

    def _is_meaningful(self, token: str) -> bool:
        return len(token) > 2 and token not in COMMON_WORDS and not token.isdigit()

    def _severity(self, term: str) -> FabricationSeverity:
        if any(char.isupper() for char in term) or any(symbol in term for symbol in ("+", "#", ".", "/")):
            return FabricationSeverity.hard_warning
        if " " in term:
            return FabricationSeverity.warning
        return FabricationSeverity.info

    def _normalize(self, text: str) -> str:
        return re.sub(r"\s+", " ", text.strip(".,;:()[]{}").lower())
