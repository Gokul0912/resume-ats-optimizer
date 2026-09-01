from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from backend.app.core.config import Settings, get_settings
from backend.app.models.schemas import LlmAttempt, LlmGenerateResult, LlmProviderStatus


class LlmClientError(RuntimeError):
    pass


class ProviderUnavailableError(LlmClientError):
    pass


class AllProvidersExhaustedError(LlmClientError):
    pass


@dataclass(frozen=True)
class Provider:
    name: str
    call: Callable[[str, dict[str, Any] | None], str]
    remote: bool


class LlmClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._cache: dict[str, str] = {}

    def generate(
        self,
        prompt: str,
        schema: dict[str, Any] | None = None,
        allow_remote: bool = False,
    ) -> LlmGenerateResult:
        cache_key = self._cache_key(prompt, schema)
        if cache_key in self._cache:
            return LlmGenerateResult(text=self._cache[cache_key], provider="cache", cached=True)

        attempts: list[LlmAttempt] = []
        for provider in self._providers():
            if provider.remote and not allow_remote:
                attempts.append(
                    LlmAttempt(
                        provider=provider.name,
                        status=LlmProviderStatus.skipped,
                        message="Remote provider skipped because allow_remote is false.",
                    )
                )
                continue

            try:
                text = provider.call(prompt, schema)
            except ProviderUnavailableError as exc:
                attempts.append(
                    LlmAttempt(
                        provider=provider.name,
                        status=LlmProviderStatus.skipped,
                        message=str(exc),
                    )
                )
                continue
            except LlmClientError as exc:
                attempts.append(
                    LlmAttempt(
                        provider=provider.name,
                        status=LlmProviderStatus.failed,
                        message=str(exc),
                    )
                )
                continue

            self._cache[cache_key] = text
            attempts.append(LlmAttempt(provider=provider.name, status=LlmProviderStatus.success))
            return LlmGenerateResult(text=text, provider=provider.name, cached=False, attempts=attempts)

        raise AllProvidersExhaustedError(
            "No LLM provider produced a response. Configure a local Ollama model or enable remote "
            "providers with API keys and allow_remote=true."
        )

    def _providers(self) -> list[Provider]:
        return [
            Provider("groq", self._call_groq, remote=True),
            Provider("gemini", self._call_gemini, remote=True),
            Provider("ollama_local", self._call_ollama, remote=False),
        ]

    def _call_groq(self, prompt: str, schema: dict[str, Any] | None) -> str:
        if not self.settings.groq_api_key:
            raise ProviderUnavailableError("GROQ_API_KEY is not configured.")

        payload: dict[str, Any] = {
            "model": self.settings.groq_model,
            "messages": [{"role": "user", "content": self._prompt_with_schema(prompt, schema)}],
            "temperature": 0.2,
        }
        response = self._post_json(
            "https://api.groq.com/openai/v1/chat/completions",
            payload,
            headers={"Authorization": f"Bearer {self.settings.groq_api_key}"},
        )
        return response["choices"][0]["message"]["content"]

    def _call_gemini(self, prompt: str, schema: dict[str, Any] | None) -> str:
        if not self.settings.gemini_api_key:
            raise ProviderUnavailableError("GEMINI_API_KEY is not configured.")

        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.settings.gemini_model}:generateContent?key={self.settings.gemini_api_key}"
        )
        payload = {"contents": [{"parts": [{"text": self._prompt_with_schema(prompt, schema)}]}]}
        response = self._post_json(url, payload)
        return response["candidates"][0]["content"]["parts"][0]["text"]

    def _call_ollama(self, prompt: str, schema: dict[str, Any] | None) -> str:
        payload = {
            "model": self.settings.ollama_model,
            "prompt": self._prompt_with_schema(prompt, schema),
            "stream": False,
        }
        response = self._post_json(f"{self.settings.ollama_base_url}/api/generate", payload)
        return response["response"]

    def _post_json(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        request_headers = {"Content-Type": "application/json"}
        request_headers.update(headers or {})
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=request_headers,
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=self.settings.llm_timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 403, 404}:
                raise ProviderUnavailableError(f"Provider rejected request with HTTP {exc.code}.") from exc
            if exc.code in {408, 409, 425, 429, 500, 502, 503, 504}:
                raise LlmClientError(f"Provider failed with retryable HTTP {exc.code}.") from exc
            raise LlmClientError(f"Provider failed with HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError, IndexError) as exc:
            raise LlmClientError(f"Provider call failed: {exc}") from exc

    def _prompt_with_schema(self, prompt: str, schema: dict[str, Any] | None) -> str:
        if not schema:
            return prompt
        return (
            f"{prompt}\n\nReturn only valid JSON matching this schema:\n"
            f"{json.dumps(schema, sort_keys=True)}"
        )

    def _cache_key(self, prompt: str, schema: dict[str, Any] | None) -> str:
        normalized = json.dumps(
            {"prompt": prompt, "schema": schema},
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
