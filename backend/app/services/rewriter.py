from __future__ import annotations

import json
import re

from backend.app.models.schemas import RewriteResult, RewriteSuggestion, RewriteTarget
from backend.app.services.fabrication_guard import FabricationGuard
from backend.app.services.llm_client import AllProvidersExhaustedError, LlmClient


ACTION_VERBS = [
    "Built",
    "Designed",
    "Implemented",
    "Optimized",
    "Delivered",
    "Improved",
    "Led",
    "Owned",
    "Created",
    "Maintained",
]

REWRITE_SCHEMA = {
    "type": "object",
    "properties": {
        "rewritten": {"type": "string"},
        "changed_terms": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "number"},
    },
    "required": ["rewritten", "changed_terms", "confidence"],
}


class Rewriter:
    def __init__(
        self,
        llm_client: LlmClient | None = None,
        guard: FabricationGuard | None = None,
    ) -> None:
        self.llm_client = llm_client or LlmClient()
        self.guard = guard or FabricationGuard()

    def rewrite(
        self,
        targets: list[RewriteTarget],
        used_verbs: list[str] | None = None,
        allow_remote: bool = False,
    ) -> RewriteResult:
        used = set(used_verbs or [])
        suggestions: list[RewriteSuggestion] = []
        for target in targets:
            suggestions.append(self._rewrite_one(target, used, allow_remote))
        return RewriteResult(suggestions=suggestions)

    def _rewrite_one(
        self,
        target: RewriteTarget,
        used_verbs: set[str],
        allow_remote: bool,
    ) -> RewriteSuggestion:
        allowed_keywords = self._keywords_present_in_source(target.text, target.relevant_keywords)
        prompt = self._prompt(target, allowed_keywords, used_verbs)

        try:
            result = self.llm_client.generate(prompt, schema=REWRITE_SCHEMA, allow_remote=allow_remote)
            parsed = self._parse_llm_json(result.text)
            after = parsed["rewritten"].strip()
            changed_terms = [str(term) for term in parsed.get("changed_terms", [])]
            confidence = float(parsed.get("confidence", 0.5))
            provider = result.provider
        except (AllProvidersExhaustedError, ValueError, KeyError, TypeError, json.JSONDecodeError):
            after, changed_terms, confidence = self._deterministic_rewrite(
                target.text,
                allowed_keywords,
                used_verbs,
            )
            provider = "deterministic"

        guard_result = self.guard.check(
            source_text=target.text,
            rewritten_text=after,
            allowed_terms=allowed_keywords,
        )
        warnings = [finding.message for finding in guard_result.findings]
        if not guard_result.safe:
            confidence = min(confidence, 0.45)

        return RewriteSuggestion(
            target_id=target.id,
            before=target.text,
            after=after,
            changed_terms=changed_terms,
            confidence=max(0.0, min(1.0, round(confidence, 3))),
            provider=provider,
            warnings=warnings,
        )

    def _deterministic_rewrite(
        self,
        text: str,
        allowed_keywords: list[str],
        used_verbs: set[str],
    ) -> tuple[str, list[str], float]:
        cleaned = text.strip().rstrip(".")
        verb = self._select_verb(cleaned, used_verbs)
        remainder = re.sub(r"^[A-Za-z]+\s+", "", cleaned).strip()

        prefix_terms = [keyword for keyword in allowed_keywords if keyword.lower() not in cleaned[:60].lower()]
        after = f"{verb} {remainder}" if remainder else cleaned
        if prefix_terms:
            after = f"{verb} {', '.join(prefix_terms)} experience by {remainder}"

        after = re.sub(r"\s+", " ", after).strip()
        if after and not after.endswith("."):
            after += "."

        changed_terms = [keyword for keyword in allowed_keywords if keyword.lower() in after.lower()]
        confidence = 0.78 if changed_terms else 0.62
        return after, changed_terms, confidence

    def _keywords_present_in_source(self, source: str, keywords: list[str]) -> list[str]:
        lower_source = source.lower()
        allowed = []
        for keyword in keywords:
            normalized = keyword.strip()
            if normalized and re.search(rf"(?<![\w+#/-]){re.escape(normalized.lower())}(?![\w+#/-])", lower_source):
                allowed.append(normalized)
        return self._dedupe(allowed)

    def _select_verb(self, text: str, used_verbs: set[str]) -> str:
        existing = text.split(" ", 1)[0].strip(".,;:")
        if existing and existing not in used_verbs:
            return existing[0].upper() + existing[1:]
        for verb in ACTION_VERBS:
            if verb not in used_verbs:
                return verb
        return existing or "Delivered"

    def _prompt(self, target: RewriteTarget, allowed_keywords: list[str], used_verbs: set[str]) -> str:
        return (
            "You are a resume editor. Never invent facts, skills, tools, employers, titles, "
            "or metrics. Rephrase only what is present in the original text.\n\n"
            f"Original {target.kind}: {target.text}\n"
            f"Relevant keywords allowed only if already supported: {allowed_keywords}\n"
            f"Used verbs to avoid: {sorted(used_verbs)}\n"
            "Rules: preserve every fact, add no new numbers, one resume-style line, no first person."
        )

    def _parse_llm_json(self, text: str) -> dict[str, object]:
        stripped = text.strip()
        if stripped.startswith("```"):
            stripped = re.sub(r"^```(?:json)?", "", stripped).strip()
            stripped = re.sub(r"```$", "", stripped).strip()
        parsed = json.loads(stripped)
        if not isinstance(parsed, dict):
            raise ValueError("LLM response must be a JSON object.")
        return parsed

    def _dedupe(self, values: list[str]) -> list[str]:
        seen: set[str] = set()
        deduped: list[str] = []
        for value in values:
            key = value.lower()
            if key not in seen:
                seen.add(key)
                deduped.append(value)
        return deduped
