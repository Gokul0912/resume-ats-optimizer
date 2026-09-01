from pathlib import Path

from backend.app.models.schemas import (
    ExperienceItem,
    ProjectItem,
    ResumeBullet,
    StructuredResume,
)
from backend.app.services.master_bank import MasterBankStore


def test_master_bank_imports_resume_and_enriches_bullets(tmp_path: Path) -> None:
    store = MasterBankStore(tmp_path / "bank.json")
    resume = StructuredResume(
        skills=["Python, FastAPI, PostgreSQL", "Leadership"],
        experience=[
            ExperienceItem(
                company="Acme",
                title="Backend Engineer",
                bullets=[
                    ResumeBullet(
                        id="b1",
                        text="Built FastAPI services used by 120 internal users.",
                    )
                ],
            )
        ],
    )

    bank = store.import_resume(resume)

    assert (tmp_path / "bank.json").exists()
    assert "Python" in bank.skills["languages"]
    assert "Leadership" in bank.skills["soft_skills"]
    assert bank.experience[0].bullets[0].metric == "Built FastAPI services used by 120 internal users"
    assert "fastapi" in bank.experience[0].bullets[0].tags


def test_master_bank_merges_projects_by_stable_key(tmp_path: Path) -> None:
    store = MasterBankStore(tmp_path / "bank.json")
    first = ProjectItem(
        id="portfolio",
        name="Portfolio",
        tech=["React"],
        bullets=[ResumeBullet(id="p1", text="Built responsive portfolio pages.")],
    )
    second = ProjectItem(
        id="portfolio",
        name="Portfolio",
        tech=["Next.js"],
        bullets=[ResumeBullet(id="p2", text="Improved page speed by 30%.")],
    )

    store.add_project(first)
    bank = store.add_project(second)

    assert len(bank.projects) == 1
    assert bank.projects[0].tech == ["React", "Next.js"]


def test_master_bank_converts_to_structured_resume(tmp_path: Path) -> None:
    store = MasterBankStore(tmp_path / "bank.json")
    store.import_resume(
        StructuredResume(
            skills=["React, TypeScript"],
            projects=[ProjectItem(name="Dashboard", tech=["React"])],
        )
    )

    resume = store.to_structured_resume()

    assert "React" in resume.skills
    assert "TypeScript" in resume.skills
    assert resume.projects[0].name == "Dashboard"
