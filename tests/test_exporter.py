import base64
import io

from backend.app.models.schemas import (
    ContactInfo,
    EducationItem,
    ExperienceItem,
    ProjectItem,
    ResumeBullet,
    StructuredResume,
)
from backend.app.services.exporter import Exporter


def test_exporter_builds_docx_pdf_and_self_check() -> None:
    resume = StructuredResume(
        contact=ContactInfo(
            name="Jane Doe",
            email="jane@example.com",
            phone="+1 555 123 4567",
            links=["github.com/jane"],
        ),
        summary="Backend engineer focused on reliable APIs.",
        skills=["Python", "FastAPI", "PostgreSQL"],
        experience=[
            ExperienceItem(
                title="Backend Engineer",
                company="Acme",
                start="Jan 2021",
                end="Present",
                bullets=[
                    ResumeBullet(id="b1", text="Built FastAPI services for internal users.")
                ],
            )
        ],
        education=[EducationItem(school="State University", degree="B.S. Computer Science", year="2018")],
    )

    result = Exporter().export(resume)
    docx = base64.b64decode(result.docx.base64_content)
    pdf = base64.b64decode(result.pdf.base64_content)

    assert docx.startswith(b"PK")
    assert pdf.startswith(b"%PDF")
    assert "Experience" in result.raw_text
    assert result.self_check.failed_count == 0


def test_exporter_can_preserve_uploaded_docx_template() -> None:
    from docx import Document
    from docx.shared import RGBColor

    template = Document()
    name = template.add_paragraph()
    run = name.add_run("Jane Doe")
    run.bold = True
    run.font.color.rgb = RGBColor(120, 40, 20)
    template.add_paragraph("jane@example.com | +1 555 123 4567")
    template.add_paragraph("PROFILE")
    template.add_paragraph("Old summary")
    template.add_paragraph("SKILLS")
    template.add_paragraph("Old skills")
    template.add_paragraph("PROFESSIONAL EXPERIENCE")
    template.add_paragraph("Old Role | Old Co")
    template.add_paragraph("Old bullet")
    output = io.BytesIO()
    template.save(output)

    resume = StructuredResume(
        contact=ContactInfo(name="Jane Doe", email="jane@example.com", phone="+1 555 123 4567"),
        summary="New Shopify-relevant summary.",
        skills=["Frontend: HTML, CSS, JavaScript"],
        experience=[
            ExperienceItem(
                title="Frontend Developer",
                company="Acme",
                start="2024",
                end="Present",
                bullets=[ResumeBullet(id="b1", text="Built responsive storefront interfaces.")],
            )
        ],
    )

    result = Exporter().export_from_template(resume, output.getvalue(), "resume.docx")
    exported = Document(io.BytesIO(base64.b64decode(result.docx.base64_content)))
    texts = [paragraph.text for paragraph in exported.paragraphs]

    assert "New Shopify-relevant summary." in texts
    assert "Frontend: HTML, CSS, JavaScript" in texts
    assert "Frontend Developer | Acme | 2024 - Present" in texts
    assert "Built responsive storefront interfaces." in texts
    assert exported.paragraphs[0].runs[0].font.color.rgb == RGBColor(120, 40, 20)


def test_exporter_applies_entry_spacing_and_hanging_indents() -> None:
    from docx import Document

    resume = StructuredResume(
        skills=["Python"],
        experience=[
            ExperienceItem(
                title="Engineer",
                company="Acme",
                bullets=[ResumeBullet(id="b1", text="Built a long backend integration bullet that wraps cleanly under the bullet text.")],
            )
        ],
        projects=[
            ProjectItem(
                name="Project One",
                description="A project description.",
                domain="AI",
                repo_url="https://github.com/example/project-one",
                demo_url="https://demo.example.com/project-one",
                tech=["Python", "FastAPI"],
                bullets=[ResumeBullet(id="p1", text="Implemented a long project bullet that should keep wrapped lines aligned.")],
            ),
            ProjectItem(name="Project Two", tech=["React"]),
        ],
    )

    result = Exporter().export(resume)
    exported = Document(io.BytesIO(base64.b64decode(result.docx.base64_content)))
    paragraphs = {paragraph.text: paragraph for paragraph in exported.paragraphs if paragraph.text}

    assert paragraphs["Engineer | Acme"].paragraph_format.space_before.pt == 10
    assert paragraphs["Engineer | Acme"].paragraph_format.space_after.pt == 4
    assert paragraphs["Engineer | Acme"].paragraph_format.keep_with_next
    assert paragraphs["Project One"].paragraph_format.space_before.pt == 10
    assert "Domain: AI | GitHub: https://github.com/example/project-one | Demo: https://demo.example.com/project-one" in paragraphs
    assert paragraphs["Project One"].paragraph_format.space_after.pt == 4
    assert paragraphs["Project One"].paragraph_format.keep_with_next
    assert paragraphs["Tech Stack: Python, FastAPI"].paragraph_format.space_after.pt == 10

    bullet = paragraphs["Built a long backend integration bullet that wraps cleanly under the bullet text."]
    assert round(bullet.paragraph_format.left_indent.inches, 2) == 0.25
    assert round(bullet.paragraph_format.first_line_indent.inches, 2) == -0.15
