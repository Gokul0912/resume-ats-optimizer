from __future__ import annotations

import base64
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.models.schemas import StructuredResume
from backend.app.services.exporter import Exporter
from backend.app.services.resume_parser import ResumeParser


SOURCE = Path(r"C:\Game\Gokul_K_Resume (2).docx")
OUT_DOCX = Path(r"C:\Users\USER\Downloads\tailored-resume-shopify-fixed.docx")
OUT_PDF = Path(r"C:\Users\USER\Downloads\tailored-resume-shopify-fixed.pdf")


def build_tailored_resume(parsed: StructuredResume) -> StructuredResume:
    resume = parsed.model_copy(deep=True)

    resume.summary = (
        "Full-stack software developer with hands-on experience building responsive, "
        "user-facing web applications, REST/API integrations, database-backed workflows, "
        "and production-ready platform features. Strong foundation in JavaScript, "
        "TypeScript, HTML, CSS, React, Next.js, Node.js, Git, API integration, debugging, "
        "performance improvement, and UX-focused delivery relevant to e-commerce "
        "storefront development."
    )

    resume.skills = [
        "Frontend: JavaScript, TypeScript, HTML, CSS, React, Next.js, Tailwind CSS",
        "E-commerce-adjacent UX: Responsive interfaces, navigation flows, search functionality, UI/UX wireframes, accessibility",
        "Backend & Integrations: Node.js, Express.js, FastAPI, REST APIs, third-party APIs, Authentication & Authorization",
        "Databases: PostgreSQL, SQLite, MySQL, Prisma ORM",
        "Tools: Git, GitHub, Postman, GitHub Actions, CI/CD",
        "Cloud & AI: AWS, Docker, OpenAI APIs, RAG, Vector Databases",
    ]

    for job in resume.experience:
        company = (job.company or "").lower()
        if "cooveb" in company:
            job.bullets = [
                job.bullets[0].model_copy(
                    update={
                        "text": (
                            "Developed responsive, user-facing travel and hospitality platform "
                            "features using TypeScript, Node.js, PostgreSQL, and REST APIs."
                        )
                    }
                ),
                job.bullets[1].model_copy(
                    update={
                        "text": (
                            "Built database-backed workflows for hotel search, itinerary "
                            "generation, supplier integrations, and customer-facing platform features."
                        )
                    }
                ),
                job.bullets[3].model_copy(
                    update={
                        "text": (
                            "Integrated AWS services, vector search infrastructure, and third-party "
                            "APIs for production deployments."
                        )
                    }
                ),
                job.bullets[4].model_copy(
                    update={
                        "text": (
                            "Collaborated with product and engineering teams to improve performance, "
                            "reliability, deployment workflows, and user experience."
                        )
                    }
                ),
            ]
        elif "sierra" in company:
            job.title = "Technical Trainee"
            job.bullets = [
                job.bullets[0],
                job.bullets[1],
                job.bullets[3].model_copy(
                    update={
                        "text": (
                            "Delivered analytics dashboards combining predictive insights and visual "
                            "reporting to support faster business decision-making."
                        )
                    }
                ),
            ]
        elif "nexus" in company:
            job.bullets = [
                job.bullets[0].model_copy(
                    update={
                        "text": (
                            "Assisted in developing full-stack web applications with responsive, "
                            "user-friendly interfaces."
                        )
                    }
                ),
                job.bullets[1].model_copy(
                    update={
                        "text": (
                            "Troubleshot and resolved issues in order management, search functionality, "
                            "and navigation flows."
                        )
                    }
                ),
                job.bullets[3].model_copy(
                    update={
                        "text": (
                            "Integrated API-based intelligent features, including search relevance "
                            "and data filtering logic, into existing workflows."
                        )
                    }
                ),
                job.bullets[4].model_copy(
                    update={
                        "text": (
                            "Collaborated on UI/UX wireframes and prototypes to improve usability, "
                            "accessibility, and end-to-end feature delivery."
                        )
                    }
                ),
            ]

    wanted_projects = {"Finance Management Dashboard", "Veltrix", "AI Threat Shield"}
    resume.projects = [project for project in resume.projects if project.name in wanted_projects]
    return resume


def main() -> None:
    parsed = ResumeParser().parse_bytes(SOURCE.read_bytes(), SOURCE.name).structured
    tailored = build_tailored_resume(parsed)
    exported = Exporter().export(tailored)
    OUT_DOCX.write_bytes(base64.b64decode(exported.docx.base64_content))
    OUT_PDF.write_bytes(base64.b64decode(exported.pdf.base64_content))
    print(f"Wrote {OUT_DOCX}")
    print(f"Wrote {OUT_PDF}")
    print(f"ATS self-check: {exported.self_check.format_compliance_score}")


if __name__ == "__main__":
    main()
