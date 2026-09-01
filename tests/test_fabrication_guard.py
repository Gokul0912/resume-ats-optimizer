from backend.app.services.fabrication_guard import FabricationGuard


def test_fabrication_guard_flags_new_tool_and_metric() -> None:
    result = FabricationGuard().check(
        source_text="Built Python APIs for internal users.",
        rewritten_text="Built Kubernetes APIs for 40,000 users.",
    )

    terms = {finding.term for finding in result.findings}
    assert result.safe is False
    assert "40,000" in terms
    assert "kubernetes" in terms


def test_fabrication_guard_allows_supported_terms() -> None:
    result = FabricationGuard().check(
        source_text="Built Python APIs with FastAPI.",
        rewritten_text="Built FastAPI and Python APIs.",
    )

    assert result.safe is True
    assert result.findings == []
