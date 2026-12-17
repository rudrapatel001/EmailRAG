"""SQLite database layer for storing and querying indexed emails."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class EmailRecord:
    """Structured representation of a parsed email."""

    uid: str
    message_id: str
    sender: str
    recipients: str
    subject: str
    date: str
    body: str
    summary: str | None = None
    category: str | None = None
    raw_headers: dict[str, str] = field(default_factory=dict)


class EmailDatabase:
    """Manages local SQLite storage for indexed emails."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def init_db(self) -> None:
        """Create the emails table and performance indexes if they do not exist."""
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS emails (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uid TEXT NOT NULL UNIQUE,
                    message_id TEXT UNIQUE,
                    sender TEXT NOT NULL,
                    recipients TEXT NOT NULL DEFAULT '',
                    subject TEXT NOT NULL DEFAULT '',
                    date TEXT NOT NULL DEFAULT '',
                    body TEXT NOT NULL DEFAULT '',
                    summary TEXT,
                    category TEXT,
                    raw_headers TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_emails_date ON emails (date DESC);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_emails_sender ON emails (sender);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_emails_category ON emails (category);"
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_emails_uid ON emails (uid);")
            conn.commit()

    def get_existing_uids(self) -> set[str]:
        """Return all IMAP UIDs already stored in SQLite."""
        with self._connect() as conn:
            rows = conn.execute("SELECT uid FROM emails;").fetchall()
        return {str(row["uid"]) for row in rows}

    def insert_email(self, record: EmailRecord) -> int | None:
        """Insert a single email, skipping duplicates by UID or Message-ID.

        Returns the new row ID if inserted, or None if skipped as a duplicate.
        """
        message_id = record.message_id.strip() or None
        raw_headers_json = json.dumps(record.raw_headers, ensure_ascii=False)

        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO emails (
                    uid, message_id, sender, recipients, subject,
                    date, body, summary, category, raw_headers
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    record.uid,
                    message_id,
                    record.sender,
                    record.recipients,
                    record.subject,
                    record.date,
                    record.body,
                    record.summary,
                    record.category,
                    raw_headers_json,
                ),
            )
            conn.commit()
            if cursor.rowcount == 0:
                return None
            return int(cursor.lastrowid)

    def insert_emails_batch(
        self, records: list[EmailRecord]
    ) -> tuple[list[dict[str, Any]], int]:
        """Insert a batch of emails, skipping duplicates.

        Returns:
            A tuple of (inserted_rows_as_dicts, skipped_duplicate_count).
        """
        inserted: list[dict[str, Any]] = []
        skipped = 0

        with self._connect() as conn:
            for record in records:
                message_id = record.message_id.strip() or None
                raw_headers_json = json.dumps(record.raw_headers, ensure_ascii=False)
                cursor = conn.execute(
                    """
                    INSERT OR IGNORE INTO emails (
                        uid, message_id, sender, recipients, subject,
                        date, body, summary, category, raw_headers
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        record.uid,
                        message_id,
                        record.sender,
                        record.recipients,
                        record.subject,
                        record.date,
                        record.body,
                        record.summary,
                        record.category,
                        raw_headers_json,
                    ),
                )
                if cursor.rowcount == 0:
                    skipped += 1
                else:
                    inserted.append(
                        {
                            "id": int(cursor.lastrowid),
                            "uid": record.uid,
                            "message_id": message_id or "",
                            "sender": record.sender,
                            "recipients": record.recipients,
                            "subject": record.subject,
                            "date": record.date,
                            "body": record.body,
                            "summary": record.summary,
                            "category": record.category,
                            "raw_headers": record.raw_headers,
                        }
                    )
            conn.commit()

        return inserted, skipped

    def get_email_count(self) -> int:
        """Return the total number of stored emails."""
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM emails;").fetchone()
        return int(row["cnt"]) if row else 0

    def get_recent_emails(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return the most recent emails ordered by date descending."""
        safe_limit = max(1, min(limit, 500))
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, uid, message_id, sender, recipients, subject,
                       date, body, summary, category, raw_headers
                FROM emails
                ORDER BY date DESC, id DESC
                LIMIT ?;
                """,
                (safe_limit,),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def get_emails_by_ids(self, email_ids: list[int]) -> list[dict[str, Any]]:
        """Return emails matching the given SQLite row IDs."""
        if not email_ids:
            return []
        placeholders = ",".join("?" for _ in email_ids)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT id, uid, message_id, sender, recipients, subject,
                       date, body, summary, category, raw_headers
                FROM emails
                WHERE id IN ({placeholders})
                ORDER BY date DESC, id DESC;
                """,
                tuple(email_ids),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def update_summary(self, email_id: int, summary: str) -> None:
        """Cache a generated one-line summary for an email."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE emails SET summary = ? WHERE id = ?;",
                (summary.strip(), email_id),
            )
            conn.commit()

    def update_category(self, email_id: int, category: str) -> None:
        """Cache a generated category for an email."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE emails SET category = ? WHERE id = ?;",
                (category.strip(), email_id),
            )
            conn.commit()

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        try:
            item["raw_headers"] = json.loads(item.get("raw_headers") or "{}")
        except json.JSONDecodeError:
            item["raw_headers"] = {}
        return item
