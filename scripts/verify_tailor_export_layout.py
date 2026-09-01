from __future__ import annotations

import base64
import sys
from pathlib import Path

from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.models.schemas import (
    ExperienceItem,
    ProjectItem,
    RankedKeyword,
    ResumeBullet,
    StructuredJobDescription,
    StructuredResume,
)
from backend.app.services.exporter import Exporter
from backend.app.services.tailor import ResumeTailor


OUTPUT_DIR = Path("output/pdf")


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    resume = StructuredResume(
        skills=["AI Integration - OpenAI, RAG, MCP, Vector Databases"],
        experience=[
            ExperienceItem(
                title="AI Engineer",
                company="Acme Labs",
                bullets=[
                    ResumeBullet(
                        id="exp_prompt",
                        text=(
                            "Designed prompt-based workflows for document drafting with "
                            "reviewable source-grounded outputs and clear approval steps."
                        ),
                    ),
                    ResumeBullet(
                        id="exp_rag",
                        text=(
                            "Built RAG-based conversational assistants using OpenAI APIs "
                            "and vector databases for internal knowledge retrieval."
                        ),
                    ),
                    ResumeBullet(
                        id="exp_long",
                        text=(
                            "Delivered a long integration bullet describing cross-functional "
                            "AI workflow implementation, retrieval quality checks, API orchestration, "
                            "and documented release validation across multiple internal user groups."
                        ),
                    ),
                ],
            )
        ],
        projects=[
            ProjectItem(
                name="Document Drafting Assistant",
                description="Built an AI drafting workflow with retrieval, review, and export steps.",
                tech=["OpenAI", "RAG", "Vector Databases", "Python"],
                bullets=[
                    ResumeBullet(
                        id="proj_1",
                        text=(
                            "Implemented a deliberately long project bullet to verify wrapped bullet "
                            "lines align beneath the bullet text instead of starting flush left."
                        ),
                    )
                ],
            ),
            ProjectItem(
                name="Knowledge Search Assistant",
                description="Created a conversational search UI for internal policies.",
                tech=["OpenAI", "RAG", "FastAPI"],
                bullets=[
                    ResumeBullet(
                        id="proj_2",
                        text="Optimized retrieval prompts and answer formatting for support teams.",
                    )
                ],
            ),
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

    tailored = ResumeTailor().tailor(resume, jd)
    before = Exporter().export(resume)
    after = Exporter().export(tailored.tailored_resume)

    before_pdf = OUTPUT_DIR / "tailor-before.pdf"
    after_pdf = OUTPUT_DIR / "tailor-after.pdf"
    before_docx = OUTPUT_DIR / "tailor-before.docx"
    after_docx = OUTPUT_DIR / "tailor-after.docx"
    diff_txt = OUTPUT_DIR / "tailor-skills-diff.txt"

    before_pdf.write_bytes(base64.b64decode(before.pdf.base64_content))
    after_pdf.write_bytes(base64.b64decode(after.pdf.base64_content))
    before_docx.write_bytes(base64.b64decode(before.docx.base64_content))
    after_docx.write_bytes(base64.b64decode(after.docx.base64_content))

    before_skills = _extract_skills(before_docx)
    after_skills = _extract_skills(after_docx)
    diff_txt.write_text(
        "\n".join(
            [
                "BEFORE SKILLS:",
                before_skills,
                "",
                "AFTER SKILLS:",
                after_skills,
                "",
                "GAP REPORT:",
                tailored.model_dump_json(indent=2),
            ]
        ),
        encoding="utf-8",
    )

    print(f"wrote {before_docx}")
    print(f"wrote {after_docx}")
    print(f"wrote {before_pdf}")
    print(f"wrote {after_pdf}")
    print(f"wrote {diff_txt}")
    print("BEFORE SKILLS:", before_skills)
    print("AFTER SKILLS:", after_skills)

    stress_pdf = OUTPUT_DIR / "layout-stress-after.pdf"
    stress = Exporter().export(_stress_resume())
    stress_pdf.write_bytes(base64.b64decode(stress.pdf.base64_content))
    print(f"wrote {stress_pdf}")


def _extract_skills(path: Path) -> str:
    document = Document(path)
    paragraphs = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
    for index, text in enumerate(paragraphs):
        if text.upper() == "SKILLS":
            values: list[str] = []
            for value in paragraphs[index + 1 :]:
                if value.upper() in {
                    "PROFILE",
                    "PROFESSIONAL EXPERIENCE",
                    "PROJECTS",
                    "EDUCATION",
                    "CERTIFICATIONS",
                }:
                    break
                values.append(value)
            return "\n".join(values)
    return ""


def _stress_resume() -> StructuredResume:
    projects = []
    for index in range(1, 13):
        projects.append(
            ProjectItem(
                name=f"Spacing Stress Project {index}",
                description=(
                    "Created a project entry with enough text to exercise spacing, wrapping, "
                    "and page-break behavior in the exported PDF."
                ),
                tech=["Python", "FastAPI", "OpenAI", "PostgreSQL"],
                bullets=[
                    ResumeBullet(
                        id=f"stress_{index}",
                        text=(
                            "Implemented a long bullet that wraps across multiple rendered lines "
                            "so hanging indentation can be checked visually under the bullet text "
                            "rather than under the bullet marker."
                        ),
                    )
                ],
            )
        )
    return StructuredResume(
        skills=["Python, FastAPI, OpenAI, PostgreSQL"],
        experience=[
            ExperienceItem(
                title="Backend Engineer",
                company="Stress Co",
                bullets=[
                    ResumeBullet(
                        id="stress_exp",
                        text=(
                            "Delivered a long backend platform bullet that wraps across lines "
                            "to validate hanging indentation in professional experience entries."
                        ),
                    )
                ],
            )
        ],
        projects=projects,
    )


if __name__ == "__main__":
    main()
