"""Unit tests for the SQLite EmailDatabase layer."""

from __future__ import annotations

from pathlib import Path

from database import EmailDatabase, EmailRecord


def _sample_record(
    uid: str = "1", message_id: str = "<msg-1@example.com>"
) -> EmailRecord:
    return EmailRecord(
        uid=uid,
        message_id=message_id,
        sender="Alice <alice@example.com>",
        recipients="Bob <bob@example.com>",
        subject="Project Apollo Update",
        date="2026-12-17T10:00:00+00:00",
        body="Launch is confirmed for Friday at 2 PM.",
        raw_headers={"From": "Alice <alice@example.com>"},
    )


def test_insert_and_deduplicate(tmp_path: Path) -> None:
    db = EmailDatabase(tmp_path / "test.db")
    rec = _sample_record()

    inserted, skipped = db.insert_emails_batch([rec])
    assert len(inserted) == 1
    assert skipped == 0
    assert db.get_email_count() == 1

    # Re-inserting the same UID / Message-ID should be skipped
    inserted2, skipped2 = db.insert_emails_batch([rec])
    assert len(inserted2) == 0
    assert skipped2 == 1
    assert db.get_email_count() == 1


def test_update_summary_and_category(tmp_path: Path) -> None:
    db = EmailDatabase(tmp_path / "test.db")
    row_id = db.insert_email(_sample_record())
    assert row_id is not None

    db.update_summary(row_id, "Project Apollo launches Friday at 2 PM.")
    db.update_category(row_id, "Important")

    recent = db.get_recent_emails(limit=5)
    assert len(recent) == 1
    assert recent[0]["summary"] == "Project Apollo launches Friday at 2 PM."
    assert recent[0]["category"] == "Important"
