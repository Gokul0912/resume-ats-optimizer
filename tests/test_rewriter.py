from backend.app.models.schemas import LlmGenerateResult, RewriteTarget
from backend.app.services.llm_client import AllProvidersExhaustedError
from backend.app.services.rewriter import Rewriter


class ExhaustedClient:
    def generate(self, prompt, schema=None, allow_remote=False):  # type: ignore[no-untyped-def]
        raise AllProvidersExhaustedError("No providers.")


class JsonClient:
    def __init__(self, text: str) -> None:
        self.text = text

    def generate(self, prompt, schema=None, allow_remote=False):  # type: ignore[no-untyped-def]
        return LlmGenerateResult(text=self.text, provider="test")


def test_rewriter_falls_back_to_grounded_deterministic_suggestion() -> None:
    result = Rewriter(llm_client=ExhaustedClient()).rewrite(
        targets=[
            RewriteTarget(
                id="b1",
                text="Built Python APIs for internal users",
                relevant_keywords=["Python", "Kubernetes"],
            )
        ],
        used_verbs=["Built"],
    )

    suggestion = result.suggestions[0]
    assert suggestion.target_id == "b1"
    assert suggestion.before == "Built Python APIs for internal users"
    assert "Python" in suggestion.after
    assert "Kubernetes" not in suggestion.after
    assert suggestion.provider == "deterministic"
    assert suggestion.accepted is None


def test_rewriter_downgrades_unsafe_llm_rewrite() -> None:
    client = JsonClient(
        '{"rewritten":"Built Kubernetes APIs for 50,000 users.",'
        '"changed_terms":["Kubernetes"],"confidence":0.92}'
    )

    result = Rewriter(llm_client=client).rewrite(
        targets=[RewriteTarget(id="b1", text="Built Python APIs for internal users")]
    )

    suggestion = result.suggestions[0]
    assert suggestion.provider == "test"
    assert suggestion.confidence <= 0.45
    assert any("Kubernetes" in warning or "50,000" in warning for warning in suggestion.warnings)
