"""Integration tests for Flask REST and SSE endpoints with mocked RAG."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app import create_app
from config import Settings
from database import EmailDatabase, EmailRecord


class FakeRAGEngine:
    """Offline stand-in for RAGEngine so API tests run without network calls."""

    def __init__(self) -> None:
        self._key = "fake-key"

    def set_api_key(self, api_key: str) -> None:
        if api_key.strip():
            self._key = api_key.strip()

    def get_active_api_key(self, override_key: str | None = None) -> str:
        return override_key or self._key

    def index_emails(self, emails: list[dict[str, Any]]) -> int:
        return len(emails)

    def answer_question(
        self, question: str, *, total_email_count: int, **_: Any
    ) -> dict[str, Any]:
        return {
            "answer": f"Mock answer for: {question} (total: {total_email_count})",
            "sources": [
                {
                    "email_id": "1",
                    "sender": "alice@example.com",
                    "subject": "Project Apollo",
                    "date": "2026-12-17",
                }
            ],
        }

    def summarize_email(self, email_item: dict[str, Any], **_: Any) -> str:
        return f"Summary of {email_item['subject']}"

    def categorize_email(self, email_item: dict[str, Any], **_: Any) -> str:
        return "Urgent" if "expire" in email_item["subject"].lower() else "Important"


def _make_client(tmp_path: Path):
    settings = Settings(
        nvidia_api_key="fake-key",
        embedding_model="sentence-transformers/all-MiniLM-L6-v2",
        flask_host="127.0.0.1",
        flask_port=5000,
        database_path=tmp_path / "api_test.db",
        chroma_path=tmp_path / "chroma",
        max_emails=50,
        max_query_chunks=6,
        frontend_origin="http://localhost:3000",
    )
    db = EmailDatabase(settings.database_path)
    app = create_app(settings, db=db, rag=FakeRAGEngine())
    app.config["TESTING"] = True
    return app.test_client(), db


def test_health_endpoint(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "ok"
    assert data["indexed_emails"] == 0


def test_query_summarize_and_categories(tmp_path: Path) -> None:
    client, db = _make_client(tmp_path)
    db.insert_email(
        EmailRecord(
            uid="10",
            message_id="<exp-1@example.com>",
            sender="support@groq.com",
            recipients="user@example.com",
            subject="Your API Key will expire in 7 days",
            date="2026-12-17T08:00:00+00:00",
            body="Please rotate your API key before expiration.",
        )
    )

    q_resp = client.post("/api/query", json={"question": "Any expiring keys?"})
    assert q_resp.status_code == 200
    assert "Mock answer" in q_resp.get_json()["answer"]

    s_resp = client.post("/api/summarize", json={"count": 5})
    assert s_resp.status_code == 200
    assert len(s_resp.get_json()["summaries"]) == 1

    c_resp = client.post("/api/categories", json={"count": 5})
    assert c_resp.status_code == 200
    assert len(c_resp.get_json()["categories"]["Urgent"]) == 1


def test_index_sse_requires_credentials(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    resp = client.get("/api/index")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "event: error" in body
    assert "required" in body.lower()
