from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

from backend.app.models.schemas import JDParseResult, RankedKeyword, StructuredJobDescription
from backend.app.services.llm_client import AllProvidersExhaustedError, LlmClient, LlmClientError


BOILERPLATE_PATTERNS = (
    re.compile(r"equal opportunity employer.*", re.I | re.S),
    re.compile(r"we are committed to diversity.*", re.I | re.S),
    re.compile(r"reasonable accommodation.*", re.I | re.S),
)

HARD_SKILLS = {
    ".net",
    "python",
    "django",
    "fastapi",
    "flask",
    "java",
    "spring",
    "javascript",
    "typescript",
    "react",
    "next.js",
    "vue.js",
    "node.js",
    "node",
    "html",
    "css",
    "sql",
    "postgresql",
    "postgres",
    "mysql",
    "mongodb",
    "redis",
    "aws",
    "azure",
    "gcp",
    "docker",
    "kubernetes",
    "terraform",
    "graphql",
    "rest",
    "rest api",
    "chatgpt",
    "prompt engineering",
    "bubble.io",
    "shopify",
    "liquid",
    "e-commerce",
    "ecommerce",
    "seo",
    "search engine optimization",
    "figma",
    "microservices",
    "ci/cd",
    "jenkins",
    "github actions",
    "machine learning",
    "llm",
    "rag",
    "pandas",
    "spark",
    "kafka",
    "linux",
    "git",
    "redux",
    "tailwind",
    "tailwind css",
    "material ui",
    "prisma",
    "sqlite",
    "supabase",
    "firebase",
    "vercel",
    "netlify",
    "salesforce",
    "hubspot",
    "restful apis",
    "websocket",
    "websockets",
    "oauth",
    "jwt",
    "auth0",
    "elasticsearch",
    "opensearch",
    "snowflake",
    "bigquery",
    "databricks",
    "airflow",
    "celery",
    "rabbitmq",
    "pytest",
    "jest",
    "playwright",
    "cypress",
    "vitest",
    "langchain",
    "llamaindex",
    "vector databases",
    "pinecone",
    "weaviate",
    "qdrant",
}

SOFT_SKILLS = {
    "leadership",
    "communication",
    "collaboration",
    "ownership",
    "mentoring",
    "stakeholder management",
    "problem solving",
    "cross-functional",
    "analytical",
}

SENIORITY_PATTERNS = (
    ("principal", re.compile(r"\bprincipal\b", re.I)),
    ("staff", re.compile(r"\bstaff\b", re.I)),
    ("senior", re.compile(r"\bsenior|sr\.\b", re.I)),
    ("lead", re.compile(r"\blead\b", re.I)),
    ("mid", re.compile(r"\bmid[- ]level|software engineer\b", re.I)),
    ("junior", re.compile(r"\bjunior|entry[- ]level\b", re.I)),
)

QUALIFICATION_PATTERN = re.compile(
    r"(?:\b\d+\+?\s*(?:years|yrs)[^.;\n]*|"
    r"\b(?:bachelor'?s?|master'?s?|phd|doctorate|degree)[^.;\n]*)",
    re.I,
)

RESPONSIBILITY_HINT = re.compile(
    r"\b(?:design|build|develop|own|lead|mentor|implement|maintain|scale|optimize|collaborate|"
    r"architect|deliver|manage|improve|debug|troubleshoot)\b",
    re.I,
)

NICE_TO_HAVE_HINT = re.compile(r"\b(?:preferred|nice to have|bonus|plus|optional)\b", re.I)
REQUIRED_HINT = re.compile(r"\b(?:required|requirements|must have|minimum qualifications)\b", re.I)
TOKEN_PATTERN = re.compile(r"\b[a-z][a-z0-9+#./-]{1,}\b", re.I)

GENERIC_KEYWORD_STOPWORDS = {
    "ability",
    "api",
    "apis",
    "build",
    "built",
    "candidate",
    "create",
    "data",
    "develop",
    "developer",
    "development",
    "document",
    "documents",
    "experience",
    "fix",
    "functionality",
    "images",
    "input",
    "inputs",
    "issue",
    "issues",
    "knowledge",
    "manage",
    "maintain",
    "minimum",
    "opening",
    "openings",
    "optimize",
    "other",
    "platform",
    "requirements",
    "responsibilities",
    "responsibility",
    "role",
    "salary",
    "skill",
    "skills",
    "smooth",
    "store",
    "stores",
    "text",
    "theme",
    "themes",
    "troubleshoot",
    "user",
    "website",
    "websites",
    "work",
}

GENERIC_PHRASE_PATTERNS = (
    re.compile(r"^(?:key\s+)?responsibilities?$", re.I),
    re.compile(r"^other requirements?$", re.I),
    re.compile(r"^who can apply$", re.I),
)

TECHNICAL_MULTIWORD_HINTS = {
    "app integrations",
    "payment gateways",
    "responsive storefronts",
    "search engine optimization",
    "shopify theme customization",
    "third-party apps",
    "user experience",
    "website speed",
}

TERM_ALIASES = {
    "apis": "API",
    "large language models": "LLM",
    "llms": "LLM",
    "nextjs": "Next.js",
    "node": "Node.js",
    "nodejs": "Node.js",
    "postgres": "PostgreSQL",
    "react.js": "React",
    "reactjs": "React",
    "rest apis": "REST API",
    "rest api": "REST API",
    "restful apis": "REST API",
    "retrieval augmented generation": "RAG",
    "tailwind": "Tailwind CSS",
    "tailwind css": "Tailwind CSS",
    "vector database": "Vector Databases",
    "vector databases": "Vector Databases",
}


class JDParser:
    def __init__(self, llm_client: LlmClient | None = None) -> None:
        self.llm_client = llm_client or LlmClient()

    def parse(self, raw_text: str, allow_remote: bool = False) -> JDParseResult:
        cleaned, removed_boilerplate = self._remove_boilerplate(raw_text)
        llm_structured = self._parse_with_llm(cleaned, allow_remote) if allow_remote else None
        structured = self._merge_structured(self._parse_deterministic(cleaned), llm_structured)

        metadata: dict[str, Any] = {"line_count": len(self._normalize_lines(cleaned))}
        if llm_structured:
            metadata["llm_extraction_used"] = True

        return JDParseResult(
            raw_text=cleaned,
            structured=structured,
            removed_boilerplate=removed_boilerplate,
            metadata=metadata,
        )

    def _parse_deterministic(self, cleaned: str) -> StructuredJobDescription:
        lines = self._normalize_lines(cleaned)
        lower_text = cleaned.lower()

        hard_skills = self._extract_known_terms(lower_text, HARD_SKILLS)
        soft_skills = self._extract_known_terms(lower_text, SOFT_SKILLS)
        qualifications = self._extract_qualifications(cleaned)
        responsibilities, nice_to_have = self._extract_requirement_lines(lines)
        ranked = self._rank_keywords(cleaned, hard_skills, soft_skills, qualifications)

        return StructuredJobDescription(
            company_name=self._extract_company(lines),
            role_title=self._extract_role(lines),
            hard_skills=hard_skills,
            soft_skills=soft_skills,
            qualifications=qualifications,
            responsibilities=responsibilities,
            nice_to_have=nice_to_have,
            seniority_level=self._seniority(cleaned),
            keywords_ranked=ranked,
        )

    def _parse_with_llm(
        self,
        cleaned: str,
        allow_remote: bool,
    ) -> StructuredJobDescription | None:
        schema = {
            "type": "object",
            "properties": {
                "company_name": {"type": ["string", "null"]},
                "role_title": {"type": ["string", "null"]},
                "hard_skills": {"type": "array", "items": {"type": "string"}},
                "soft_skills": {"type": "array", "items": {"type": "string"}},
                "qualifications": {"type": "array", "items": {"type": "string"}},
                "responsibilities": {"type": "array", "items": {"type": "string"}},
                "nice_to_have": {"type": "array", "items": {"type": "string"}},
                "seniority_level": {"type": ["string", "null"]},
            },
            "required": [
                "hard_skills",
                "soft_skills",
                "qualifications",
                "responsibilities",
                "nice_to_have",
            ],
        }
        prompt = (
            "Extract this job description into structured data. Return only facts explicitly "
            "present in the text. Do not infer missing skills, tools, metrics, seniority, "
            "company, or responsibilities.\n\n"
            f"Job description:\n{cleaned}"
        )
        try:
            result = self.llm_client.generate(prompt, schema=schema, allow_remote=allow_remote)
            return StructuredJobDescription.model_validate(self._json_object(result.text))
        except (AllProvidersExhaustedError, LlmClientError, ValueError, json.JSONDecodeError):
            return None

    def _merge_structured(
        self,
        deterministic: StructuredJobDescription,
        llm_structured: StructuredJobDescription | None,
    ) -> StructuredJobDescription:
        if not llm_structured:
            return deterministic

        hard_skills = self._dedupe(
            deterministic.hard_skills
            + [self._normalize_term(term) for term in llm_structured.hard_skills]
        )
        soft_skills = self._dedupe(
            deterministic.soft_skills
            + [self._normalize_term(term) for term in llm_structured.soft_skills]
        )
        qualifications = self._dedupe(deterministic.qualifications + llm_structured.qualifications)
        responsibilities = self._dedupe(
            deterministic.responsibilities + llm_structured.responsibilities
        )[:24]
        nice_to_have = self._dedupe(deterministic.nice_to_have + llm_structured.nice_to_have)[:24]

        return StructuredJobDescription(
            company_name=llm_structured.company_name or deterministic.company_name,
            role_title=llm_structured.role_title or deterministic.role_title,
            hard_skills=hard_skills,
            soft_skills=soft_skills,
            qualifications=qualifications,
            responsibilities=responsibilities,
            nice_to_have=nice_to_have,
            seniority_level=llm_structured.seniority_level or deterministic.seniority_level,
            keywords_ranked=self._merge_ranked_keywords(
                deterministic.keywords_ranked,
                hard_skills,
                soft_skills,
                qualifications,
            ),
        )

    def _remove_boilerplate(self, text: str) -> tuple[str, list[str]]:
        cleaned = text
        removed: list[str] = []
        for pattern in BOILERPLATE_PATTERNS:
            match = pattern.search(cleaned)
            if match:
                removed.append(match.group(0).strip())
                cleaned = cleaned[: match.start()].strip()
        return cleaned, removed

    def _normalize_lines(self, text: str) -> list[str]:
        lines = []
        for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            normalized = re.sub(r"\s+", " ", line).strip(" -*•\t")
            if normalized:
                lines.append(normalized)
        return lines

    def _extract_known_terms(self, lower_text: str, taxonomy: set[str]) -> list[str]:
        found = []
        for term in sorted(taxonomy, key=len, reverse=True):
            # Allow normal punctuation after acronyms such as "AWS." while still avoiding
            # partial matches inside terms like "node.js" or "ci/cd".
            if re.search(rf"(?<![\w+#/-]){re.escape(term)}(?![\w+#/-])", lower_text):
                found.append(self._normalize_term(term))
        return self._dedupe(found)

    def _extract_qualifications(self, text: str) -> list[str]:
        return self._dedupe([match.group(0).strip(" .") for match in QUALIFICATION_PATTERN.finditer(text)])

    def _extract_requirement_lines(self, lines: list[str]) -> tuple[list[str], list[str]]:
        responsibilities: list[str] = []
        nice_to_have: list[str] = []
        current_optional = False

        for line in lines:
            if NICE_TO_HAVE_HINT.search(line):
                current_optional = True
            elif REQUIRED_HINT.search(line):
                current_optional = False

            has_known_skill = any(
                re.search(rf"(?<![\w+#/-]){re.escape(skill)}(?![\w+#/-])", line, re.I)
                for skill in HARD_SKILLS
            )
            is_requirement_like = RESPONSIBILITY_HINT.search(line) or (
                current_optional and has_known_skill
            )
            if is_requirement_like and 12 <= len(line) <= 220:
                if current_optional:
                    nice_to_have.append(line)
                else:
                    responsibilities.append(line)

        return self._dedupe(responsibilities[:20]), self._dedupe(nice_to_have[:20])

    def _rank_keywords(
        self,
        text: str,
        hard_skills: list[str],
        soft_skills: list[str],
        qualifications: list[str],
    ) -> list[RankedKeyword]:
        lower_text = text.lower()
        candidates = hard_skills + soft_skills + qualifications + self._extract_phrases(text)
        counter: Counter[str] = Counter()

        for candidate in candidates:
            term = self._normalize_term(candidate)
            if not self._is_valid_keyword_candidate(term, hard_skills, soft_skills, qualifications):
                continue
            count = len(re.findall(rf"(?<!\w){re.escape(term.lower())}(?!\w)", lower_text))
            counter[term] += max(count, 1)

        ranked: list[RankedKeyword] = []
        max_frequency = max(counter.values(), default=1)
        for term, frequency in counter.most_common(40):
            position_boost = 0.15 if lower_text.find(term.lower()) < 500 else 0
            category = self._category(term, hard_skills, soft_skills, qualifications)
            category_boost = 0.15 if category in {"hard_skill", "qualification"} else 0
            weight = min(1.0, 0.45 + (frequency / max_frequency) * 0.35 + position_boost + category_boost)
            ranked.append(
                RankedKeyword(
                    term=term,
                    weight=round(weight, 3),
                    frequency=frequency,
                    category=category,
                )
            )
        return ranked

    def _merge_ranked_keywords(
        self,
        deterministic: list[RankedKeyword],
        hard_skills: list[str],
        soft_skills: list[str],
        qualifications: list[str],
    ) -> list[RankedKeyword]:
        by_term = {keyword.term.casefold(): keyword for keyword in deterministic}
        for term in hard_skills:
            by_term.setdefault(
                term.casefold(),
                RankedKeyword(term=term, weight=0.8, frequency=1, category="hard_skill"),
            )
        for term in soft_skills:
            by_term.setdefault(
                term.casefold(),
                RankedKeyword(term=term, weight=0.65, frequency=1, category="soft_skill"),
            )
        for term in qualifications:
            by_term.setdefault(
                term.casefold(),
                RankedKeyword(term=term, weight=0.75, frequency=1, category="qualification"),
            )
        return sorted(by_term.values(), key=lambda item: (-item.weight, item.term.casefold()))[:50]

    def _extract_phrases(self, text: str) -> list[str]:
        stopwords = {
            "and",
            "the",
            "for",
            "with",
            "you",
            "our",
            "are",
            "will",
            "this",
            "that",
            "from",
            "have",
            "has",
            "about",
            "team",
            "role",
            "work",
        }
        phrases: list[str] = []
        for sentence in re.split(r"[.;\n]+", text):
            tokens = [token.lower() for token in TOKEN_PATTERN.findall(sentence)]
            meaningful = [
                token
                for token in tokens
                if token not in stopwords
                and token not in GENERIC_KEYWORD_STOPWORDS
                and len(token) > 2
            ]
            for size in (4, 3, 2):
                for index in range(0, max(0, len(meaningful) - size + 1)):
                    phrase = " ".join(meaningful[index : index + size])
                    if self._is_specific_multiword_phrase(phrase):
                        phrases.append(self._display_phrase(phrase))
        return self._dedupe(phrases)[:20]

    def _is_valid_keyword_candidate(
        self,
        term: str,
        hard_skills: list[str],
        soft_skills: list[str],
        qualifications: list[str],
    ) -> bool:
        normalized = re.sub(r"\s+", " ", term.strip()).lower()
        if len(normalized) < 2:
            return False
        if any(pattern.match(normalized) for pattern in GENERIC_PHRASE_PATTERNS):
            return False
        known_terms = {item.lower() for item in hard_skills + soft_skills + qualifications}
        if normalized in known_terms:
            return True
        if " " not in normalized:
            return False
        return self._is_specific_multiword_phrase(normalized)

    def _is_specific_multiword_phrase(self, phrase: str) -> bool:
        normalized = re.sub(r"\s+", " ", phrase.strip()).lower()
        if normalized in TECHNICAL_MULTIWORD_HINTS:
            return True
        words = normalized.split()
        if len(words) < 2:
            return False
        if any(word in GENERIC_KEYWORD_STOPWORDS for word in words):
            return False
        if any(word in HARD_SKILLS for word in words):
            return True
        if any(marker in normalized for marker in ("third-party", "payment", "storefront", "engine optimization")):
            return True
        return False

    def _category(
        self,
        term: str,
        hard_skills: list[str],
        soft_skills: list[str],
        qualifications: list[str],
    ) -> str:
        lower = term.lower()
        if lower in {item.lower() for item in hard_skills}:
            return "hard_skill"
        if lower in {item.lower() for item in soft_skills}:
            return "soft_skill"
        if lower in {item.lower() for item in qualifications}:
            return "qualification"
        return "keyword"

    def _seniority(self, text: str) -> str | None:
        for label, pattern in SENIORITY_PATTERNS:
            if pattern.search(text):
                return label
        years = re.findall(r"\b(\d+)\+?\s*(?:years|yrs)\b", text, re.I)
        if years and max(int(year) for year in years) >= 5:
            return "senior"
        return None

    def _extract_role(self, lines: list[str]) -> str | None:
        for line in lines[:6]:
            if 4 <= len(line) <= 90 and re.search(
                r"\b(engineer|developer|manager|designer|analyst|architect|lead)\b",
                line,
                re.I,
            ):
                return line
        return None

    def _extract_company(self, lines: list[str]) -> str | None:
        joined = "\n".join(lines[:12])
        patterns = (
            re.compile(r"\bcompany:\s*([A-Z][A-Za-z0-9&.,' -]{2,60})\b", re.I),
            re.compile(r"\b(?:at|join)\s+([A-Z][A-Za-z0-9&.,' -]{2,60})\b"),
        )
        for pattern in patterns:
            match = pattern.search(joined)
            if match:
                return match.group(1).strip(" .,-")
        return None

    def _display_term(self, term: str) -> str:
        special = {
            "aws": "AWS",
            "gcp": "GCP",
            "sql": "SQL",
            "ci/cd": "CI/CD",
            "llm": "LLM",
            "rag": "RAG",
            "rest": "REST",
            "rest api": "REST API",
            "chatgpt": "ChatGPT",
            "prompt engineering": "Prompt Engineering",
            "bubble.io": "Bubble.io",
            "next.js": "Next.js",
            "node.js": "Node.js",
            "vue.js": "Vue.js",
            "html": "HTML",
            "css": "CSS",
            "api": "API",
            "oauth": "OAuth",
            "jwt": "JWT",
            "git": "Git",
            "redux": "Redux",
            "sqlite": "SQLite",
            "supabase": "Supabase",
            "firebase": "Firebase",
            "vercel": "Vercel",
            "netlify": "Netlify",
            "websocket": "WebSocket",
            "websockets": "WebSockets",
            "pytest": "pytest",
            "jest": "Jest",
            "playwright": "Playwright",
            "cypress": "Cypress",
            "vitest": "Vitest",
            "langchain": "LangChain",
            "llamaindex": "LlamaIndex",
            "tailwind css": "Tailwind CSS",
            "material ui": "Material UI",
            "vector databases": "Vector Databases",
            "seo": "SEO",
            "e-commerce": "E-commerce",
            "ecommerce": "E-commerce",
        }
        return special.get(term.lower(), term.title() if term.islower() else term)

    def _normalize_term(self, term: str) -> str:
        cleaned = re.sub(r"\s+", " ", term.strip())
        alias = TERM_ALIASES.get(cleaned.casefold())
        return alias or self._display_term(cleaned)

    def _display_phrase(self, phrase: str) -> str:
        return " ".join(self._display_term(part) for part in phrase.split())

    def _json_object(self, text: str) -> dict[str, Any]:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?", "", cleaned, flags=re.I).strip()
            cleaned = re.sub(r"```$", "", cleaned).strip()
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end < start:
            raise ValueError("LLM response did not contain a JSON object.")
        payload = json.loads(cleaned[start : end + 1])
        if not isinstance(payload, dict):
            raise ValueError("LLM response JSON must be an object.")
        return payload

    def _dedupe(self, values: list[str]) -> list[str]:
        seen: set[str] = set()
        deduped: list[str] = []
        for value in values:
            key = value.lower()
            if key not in seen:
                seen.add(key)
                deduped.append(value)
        return deduped
