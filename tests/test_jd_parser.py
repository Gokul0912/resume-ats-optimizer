from backend.app.services.jd_parser import JDParser


class FakeLlmClient:
    def generate(self, prompt: str, schema: dict, allow_remote: bool):  # noqa: ANN001
        class Result:
            text = """
            {
              "company_name": "Acme AI",
              "role_title": "AI Platform Engineer",
              "hard_skills": ["React.js", "Node", "Postgres", "RESTful APIs"],
              "soft_skills": ["stakeholder management"],
              "qualifications": ["3+ years building production web applications"],
              "responsibilities": ["Build AI platform workflows."],
              "nice_to_have": ["Experience with LangChain is a plus."],
              "seniority_level": "mid"
            }
            """

        return Result()


def test_jd_parser_classifies_skills_and_requirements() -> None:
    raw = """
    Senior Backend Engineer

    Required:
    - Design scalable APIs with Python, FastAPI, PostgreSQL, Docker, and AWS.
    - Mentor engineers and collaborate with product stakeholders.
    - 5+ years experience building production services.

    Preferred:
    - Kubernetes and Terraform are a plus.

    Equal Opportunity Employer statement goes here.
    """

    result = JDParser().parse(raw)

    assert result.structured.seniority_level == "senior"
    assert "Python" in result.structured.hard_skills
    assert "AWS" in result.structured.hard_skills
    assert "5+ years experience building production services" in result.structured.qualifications
    assert any("Kubernetes" in item for item in result.structured.nice_to_have)
    assert result.removed_boilerplate


def test_jd_parser_ranks_repeated_terms_higher() -> None:
    result = JDParser().parse(
        "Python engineer. Build Python APIs. Python services with Docker. Communication required."
    )

    terms = [keyword.term for keyword in result.structured.keywords_ranked]
    assert terms.index("Python") < terms.index("Docker")


def test_jd_parser_drops_generic_non_skill_keywords() -> None:
    result = JDParser().parse(
        """
        Key Responsibilities:
        1. Build responsive storefronts using Liquid, HTML, CSS, and JavaScript.
        2. Integrate third-party apps, APIs, and payment gateways.
        Other requirements: troubleshoot issues and ensure smooth functionality.
        """
    )

    terms = {keyword.term.lower() for keyword in result.structured.keywords_ranked}

    assert {"liquid", "html", "css", "javascript"}.issubset(terms)
    assert "api" not in terms
    assert "build" not in terms
    assert "other" not in terms
    assert "responsibilities" not in terms
    assert "text" not in terms


def test_jd_parser_normalizes_aliases_and_extracts_metadata() -> None:
    result = JDParser().parse(
        """
        Full Stack Developer
        Company: Acme Labs
        Build React.js apps with Node, Postgres, Tailwind CSS, and RESTful APIs.
        """
    )

    assert result.structured.company_name == "Acme Labs"
    assert result.structured.role_title == "Full Stack Developer"
    assert "React" in result.structured.hard_skills
    assert "Node.js" in result.structured.hard_skills
    assert "PostgreSQL" in result.structured.hard_skills
    assert "Tailwind CSS" in result.structured.hard_skills
    assert "REST API" in result.structured.hard_skills


def test_jd_parser_can_merge_remote_structured_extraction_when_enabled() -> None:
    result = JDParser(llm_client=FakeLlmClient()).parse(
        "Developer role. Build APIs and collaborate with stakeholders.",
        allow_remote=True,
    )

    assert result.metadata["llm_extraction_used"] is True
    assert result.structured.company_name == "Acme AI"
    assert "React" in result.structured.hard_skills
    assert "Node.js" in result.structured.hard_skills
    assert "PostgreSQL" in result.structured.hard_skills
    assert "REST API" in result.structured.hard_skills
