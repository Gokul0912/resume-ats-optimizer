from __future__ import annotations

import json
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Any

from backend.app.models.schemas import (
    ApplicationCreateRequest,
    ApplicationRecord,
    ApplicationStatus,
    ApplicationTrackerSummary,
    ApplicationUpdateRequest,
    FollowUpReminder,
)


class ApplicationNotFoundError(KeyError):
    pass


class ApplicationTrackerStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = Lock()

    def list(self) -> list[ApplicationRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM applications
                ORDER BY
                    CASE WHEN follow_up_date IS NULL THEN 1 ELSE 0 END,
                    follow_up_date ASC,
                    updated_at DESC
                """
            ).fetchall()
        return [self._record_from_row(row) for row in rows]

    def get(self, application_id: int) -> ApplicationRecord:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM applications WHERE id = ?",
                (application_id,),
            ).fetchone()
        if row is None:
            raise ApplicationNotFoundError(application_id)
        return self._record_from_row(row)

    def create(self, payload: ApplicationCreateRequest) -> ApplicationRecord:
        now = self._now()
        values = {
            "company": self._clean(payload.company),
            "role": self._clean(payload.role),
            "status": payload.status.value,
            "date_applied": self._date(payload.date_applied),
            "follow_up_date": self._date(payload.follow_up_date),
            "keyword_score": payload.keyword_score,
            "jd_source_url": self._optional_clean(payload.jd_source_url),
            "jd_text": self._optional_clean(payload.jd_text),
            "matched_keywords": self._json_list(payload.matched_keywords),
            "missing_keywords": self._json_list(payload.missing_keywords),
            "next_action": self._optional_clean(payload.next_action),
            "notes": self._optional_clean(payload.notes),
            "created_at": now,
            "updated_at": now,
        }
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO applications (
                    company, role, status, date_applied, follow_up_date, keyword_score,
                    jd_source_url, jd_text, matched_keywords, missing_keywords,
                    next_action, notes, created_at, updated_at
                )
                VALUES (
                    :company, :role, :status, :date_applied, :follow_up_date, :keyword_score,
                    :jd_source_url, :jd_text, :matched_keywords, :missing_keywords,
                    :next_action, :notes, :created_at, :updated_at
                )
                """,
                values,
            )
            application_id = int(cursor.lastrowid)
        return self.get(application_id)

    def update(self, application_id: int, payload: ApplicationUpdateRequest) -> ApplicationRecord:
        current = self.get(application_id)
        patch = payload.model_dump(exclude_unset=True)
        if not patch:
            return current

        assignments: list[str] = []
        values: dict[str, Any] = {"id": application_id, "updated_at": self._now()}
        for field, value in patch.items():
            if field in {"company", "role"} and isinstance(value, str):
                value = self._clean(value)
            elif field in {"jd_source_url", "jd_text", "next_action", "notes"}:
                value = self._optional_clean(value)
            elif field in {"matched_keywords", "missing_keywords"}:
                value = self._json_list(value or [])
            elif isinstance(value, ApplicationStatus):
                value = value.value
            elif isinstance(value, date):
                value = self._date(value)
            assignments.append(f"{field} = :{field}")
            values[field] = value

        assignments.append("updated_at = :updated_at")
        with self._lock, self._connect() as connection:
            connection.execute(
                f"UPDATE applications SET {', '.join(assignments)} WHERE id = :id",
                values,
            )
        return self.get(application_id)

    def delete(self, application_id: int) -> None:
        with self._lock, self._connect() as connection:
            cursor = connection.execute("DELETE FROM applications WHERE id = ?", (application_id,))
            if cursor.rowcount == 0:
                raise ApplicationNotFoundError(application_id)

    def summary(self, today: date | None = None) -> ApplicationTrackerSummary:
        applications = self.list()
        today = today or date.today()
        by_status: dict[str, int] = {}
        for item in applications:
            by_status[item.status.value] = by_status.get(item.status.value, 0) + 1

        applied_count = sum(
            1
            for item in applications
            if item.status
            in {
                ApplicationStatus.applied,
                ApplicationStatus.phone_screen,
                ApplicationStatus.interview,
                ApplicationStatus.offer,
                ApplicationStatus.rejected,
            }
        )
        responded = [
            item
            for item in applications
            if item.status
            in {
                ApplicationStatus.phone_screen,
                ApplicationStatus.interview,
                ApplicationStatus.offer,
                ApplicationStatus.rejected,
            }
        ]
        interviews = [
            item
            for item in applications
            if item.status in {ApplicationStatus.interview, ApplicationStatus.offer}
        ]
        response_days = [
            (item.updated_at.date() - item.date_applied).days
            for item in responded
            if item.date_applied and item.updated_at.date() >= item.date_applied
        ]
        due_follow_ups = [reminder.application for reminder in self.due_followups(today=today)]

        return ApplicationTrackerSummary(
            total=len(applications),
            by_status=by_status,
            response_rate=round(len(responded) / applied_count, 3) if applied_count else 0.0,
            interview_conversion_rate=round(len(interviews) / applied_count, 3)
            if applied_count
            else 0.0,
            average_days_to_response=round(sum(response_days) / len(response_days), 1)
            if response_days
            else None,
            due_follow_ups=due_follow_ups,
        )

    def due_followups(
        self,
        today: date | None = None,
        default_wait_days: int = 8,
    ) -> list[FollowUpReminder]:
        today = today or date.today()
        reminders: list[FollowUpReminder] = []
        for item in self.list():
            if item.status not in {ApplicationStatus.saved, ApplicationStatus.applied}:
                continue

            if item.follow_up_date and item.follow_up_date <= today:
                reminders.append(
                    FollowUpReminder(
                        application=item,
                        due_date=item.follow_up_date,
                        days_since_applied=self._days_since(item.date_applied, today),
                        reason="Scheduled follow-up date is due.",
                    )
                )
                continue

            if (
                item.status == ApplicationStatus.applied
                and item.date_applied
                and not item.follow_up_date
            ):
                days_since_applied = self._days_since(item.date_applied, today)
                if days_since_applied is not None and days_since_applied >= default_wait_days:
                    reminders.append(
                        FollowUpReminder(
                            application=item,
                            due_date=item.date_applied + timedelta(days=default_wait_days),
                            days_since_applied=days_since_applied,
                            reason=f"No response after {default_wait_days} days.",
                        )
                    )

        return sorted(reminders, key=lambda reminder: (reminder.due_date, reminder.application.id))

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company TEXT NOT NULL,
                role TEXT NOT NULL,
                status TEXT NOT NULL,
                date_applied TEXT,
                follow_up_date TEXT,
                keyword_score REAL,
                jd_source_url TEXT,
                jd_text TEXT,
                matched_keywords TEXT NOT NULL DEFAULT '[]',
                missing_keywords TEXT NOT NULL DEFAULT '[]',
                next_action TEXT,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_applications_status ON applications(status)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_applications_follow_up ON applications(follow_up_date)"
        )
        return connection

    def _record_from_row(self, row: sqlite3.Row) -> ApplicationRecord:
        return ApplicationRecord(
            id=row["id"],
            company=row["company"],
            role=row["role"],
            status=ApplicationStatus(row["status"]),
            date_applied=self._parse_date(row["date_applied"]),
            follow_up_date=self._parse_date(row["follow_up_date"]),
            keyword_score=row["keyword_score"],
            jd_source_url=row["jd_source_url"],
            jd_text=row["jd_text"],
            matched_keywords=self._parse_json_list(row["matched_keywords"]),
            missing_keywords=self._parse_json_list(row["missing_keywords"]),
            next_action=row["next_action"],
            notes=row["notes"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def _json_list(self, values: list[str]) -> str:
        deduped = []
        seen: set[str] = set()
        for value in values:
            cleaned = self._clean(value)
            key = cleaned.casefold()
            if cleaned and key not in seen:
                seen.add(key)
                deduped.append(cleaned)
        return json.dumps(deduped)

    def _parse_json_list(self, value: str | None) -> list[str]:
        if not value:
            return []
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return []
        if not isinstance(parsed, list):
            return []
        return [str(item) for item in parsed if str(item).strip()]

    def _parse_date(self, value: str | None) -> date | None:
        return date.fromisoformat(value) if value else None

    def _date(self, value: date | None) -> str | None:
        return value.isoformat() if value else None

    def _now(self) -> str:
        return datetime.now(UTC).isoformat()

    def _clean(self, value: str) -> str:
        return " ".join(value.split()).strip()

    def _optional_clean(self, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = self._clean(value)
        return cleaned or None

    def _days_since(self, applied_date: date | None, today: date) -> int | None:
        if not applied_date:
            return None
        return max(0, (today - applied_date).days)
