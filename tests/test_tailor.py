from backend.app.models.schemas import (
    ExperienceItem,
    ProjectItem,
    RankedKeyword,
    ResumeBullet,
    StructuredJobDescription,
    StructuredResume,
)
from backend.app.services.tailor import ResumeTailor


def test_tailor_classifies_chatgpt_prompt_engineering_and_bubble() -> None:
    resume = StructuredResume(
        skills=["AI Integration - OpenAI, RAG, MCP, Vector Databases"],
        experience=[
            ExperienceItem(
                bullets=[
                    ResumeBullet(
                        id="exp_prompt",
                        text="Designed prompt-based workflows for document drafting.",
                    ),
                    ResumeBullet(
                        id="exp_rag",
                        text="Built RAG-based conversational assistants using OpenAI APIs.",
                    ),
                ]
            )
        ],
    )
    jd = StructuredJobDescription(
        hard_skills=["ChatGPT", "Prompt Engineering", "Bubble.io"],
        keywords_ranked=[
            RankedKeyword(term="ChatGPT", weight=0.9, frequency=1, category="hard_skill"),
            RankedKeyword(term="Prompt Engineering", weight=0.9, frequency=1, category="hard_skill"),
            RankedKeyword(term="Bubble.io", weight=0.9, frequency=1, category="hard_skill"),
        ],
    )

    result = ResumeTailor().tailor(resume, jd)
    report = {entry.term: entry for entry in result.gap_report}
    tailored_text = result.tailored_resume.model_dump_json()
    skills_text = "\n".join(result.tailored_resume.skills)

    assert report["ChatGPT"].tier == 1
    assert report["Prompt Engineering"].tier == 2
    assert report["Bubble.io"].tier == 3
    assert "ChatGPT" in skills_text
    assert "Prompt Engineering" in skills_text
    assert "Bubble" not in tailored_text


def test_tailor_promotes_resolved_tier_three_gap_when_project_evidence_exists() -> None:
    resume = StructuredResume(
        skills=["React"],
        projects=[
            ProjectItem(
                name="Bubble.io Practice Project",
                description="Built a Bubble.io workflow for collecting form inputs and calling an API.",
                tech=["Bubble.io"],
                bullets=[
                    ResumeBullet(
                        id="bubble_project",
                        text="Built a Bubble.io workflow for collecting form inputs and calling an API.",
                    )
                ],
            )
        ],
    )
    jd = StructuredJobDescription(
        hard_skills=["Bubble.io"],
        keywords_ranked=[
            RankedKeyword(term="Bubble.io", weight=0.9, frequency=1, category="hard_skill"),
        ],
    )

    result = ResumeTailor().tailor(resume, jd)
    report = {entry.term: entry for entry in result.gap_report}

    assert report["Bubble.io"].tier == 1
    assert "Bubble.io" in result.tailored_resume.skills


def test_tailor_selects_most_relevant_projects_for_job_description() -> None:
    resume = StructuredResume(
        skills=["JavaScript", "Python"],
        projects=[
            ProjectItem(name="Weather App", domain="Frontend", tech=["React"]),
            ProjectItem(name="Shopify Storefront", domain="E-commerce", tech=["Shopify", "Liquid", "SEO"]),
            ProjectItem(name="Vision Classifier", domain="AI", tech=["Python", "TensorFlow"]),
            ProjectItem(name="Payment Checkout", domain="E-commerce", tech=["JavaScript", "Stripe"]),
            ProjectItem(name="Portfolio Site", domain="Frontend", tech=["HTML", "CSS"]),
            ProjectItem(name="Inventory Dashboard", domain="Operations", tech=["Vue.js", "PostgreSQL"]),
        ],
    )
    jd = StructuredJobDescription(
        hard_skills=["Shopify", "Liquid", "SEO", "E-commerce"],
        keywords_ranked=[
            RankedKeyword(term="Shopify", weight=0.9, frequency=1, category="hard_skill"),
            RankedKeyword(term="Liquid", weight=0.9, frequency=1, category="hard_skill"),
            RankedKeyword(term="SEO", weight=0.8, frequency=1, category="hard_skill"),
            RankedKeyword(term="E-commerce", weight=0.8, frequency=1, category="hard_skill"),
        ],
    )

    result = ResumeTailor().tailor(resume, jd)
    names = [project.name for project in result.tailored_resume.projects]

    assert len(names) == 2
    assert "Shopify Storefront" in names
    assert "Payment Checkout" in names
    assert "Weather App" not in names
    assert "Vision Classifier" not in names
