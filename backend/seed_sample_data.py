"""Seed SQLite and ChromaDB with sample emails for offline/demo testing."""

from __future__ import annotations

from config import load_settings
from database import EmailDatabase, EmailRecord
from rag_engine import RAGEngine

SAMPLE_EMAILS = [
    EmailRecord(
        uid="sample-1",
        message_id="<sample-1@example.com>",
        sender="Security Team <security@cloudhost.example>",
        recipients="you@gmail.com",
        subject="Action Required: API Key expires in 3 days",
        date="2026-12-17T09:00:00+00:00",
        body="Your production API key will expire on December 20, 2026. Rotate it in the dashboard to avoid downtime.",
    ),
    EmailRecord(
        uid="sample-2",
        message_id="<sample-2@example.com>",
        sender="Priya Sharma <priya@acme.example>",
        recipients="you@gmail.com",
        subject="Project Apollo — Friday Launch Checklist",
        date="2026-12-16T14:30:00+00:00",
        body="Hi team, final QA passed. Deployment to production is scheduled for Friday at 2:00 PM IST.",
    ),
    EmailRecord(
        uid="sample-3",
        message_id="<sample-3@example.com>",
        sender="MegaStore Deals <promo@megastore.example>",
        recipients="you@gmail.com",
        subject="Flash Sale: 50% off headphones today only!",
        date="2026-12-15T11:15:00+00:00",
        body="Use code SOUND50 at checkout before midnight to save 50% on wireless headphones.",
    ),
    EmailRecord(
        uid="sample-4",
        message_id="<sample-4@example.com>",
        sender="HR Recruiting <careers@techcorp.example>",
        recipients="you@gmail.com",
        subject="Interview Invitation: Full-Stack Developer",
        date="2026-12-14T16:00:00+00:00",
        body="We enjoyed reviewing your portfolio and would like to schedule a 45-minute technical interview next Tuesday.",
    ),
    EmailRecord(
        uid="sample-5",
        message_id="<sample-5@example.com>",
        sender="Billing <billing@isp.example>",
        recipients="you@gmail.com",
        subject="Monthly Internet Invoice #INV-2026-12",
        date="2026-12-12T06:00:00+00:00",
        body="Your monthly fiber bill of INR 999 is due on December 22, 2026. Auto-pay is enabled.",
    ),
]


def main() -> None:
    settings = load_settings()
    db = EmailDatabase(settings.database_path)
    rag = RAGEngine(settings)

    inserted, skipped = db.insert_emails_batch(SAMPLE_EMAILS)
    chunks = rag.index_emails(inserted)
    print(
        f"Seeded {len(inserted)} sample emails ({chunks} chunks). Skipped duplicates: {skipped}."
    )


if __name__ == "__main__":
    main()
