import pytest

from backend.app.core.config import Settings
from backend.app.services.llm_client import AllProvidersExhaustedError, LlmClient


class FakeLlmClient(LlmClient):
    def __init__(self) -> None:
        super().__init__(Settings())
        self.calls: list[str] = []

    def _call_groq(self, prompt, schema):  # type: ignore[no-untyped-def]
        self.calls.append("groq")
        return "groq response"

    def _call_gemini(self, prompt, schema):  # type: ignore[no-untyped-def]
        self.calls.append("gemini")
        return "gemini response"

    def _call_ollama(self, prompt, schema):  # type: ignore[no-untyped-def]
        self.calls.append("ollama")
        return "ollama response"


def test_llm_client_skips_remote_providers_without_explicit_opt_in() -> None:
    client = FakeLlmClient()

    result = client.generate("Rewrite this bullet.")

    assert result.provider == "ollama_local"
    assert result.text == "ollama response"
    assert client.calls == ["ollama"]
    assert [attempt.provider for attempt in result.attempts[:2]] == ["groq", "gemini"]


def test_llm_client_uses_cache_for_identical_prompts() -> None:
    client = FakeLlmClient()

    first = client.generate("Rewrite this bullet.")
    second = client.generate("Rewrite this bullet.")

    assert first.cached is False
    assert second.cached is True
    assert second.provider == "cache"
    assert client.calls == ["ollama"]


def test_llm_client_can_allow_remote_provider() -> None:
    client = FakeLlmClient()

    result = client.generate("Rewrite this bullet.", allow_remote=True)

    assert result.provider == "groq"
    assert result.text == "groq response"
    assert client.calls == ["groq"]


def test_llm_client_raises_when_no_provider_responds() -> None:
    client = LlmClient(Settings(ollama_base_url="http://127.0.0.1:9", llm_timeout_seconds=0.01))

    with pytest.raises(AllProvidersExhaustedError):
        client.generate("Rewrite this bullet.")
