"""Flask application entry point and REST/SSE API endpoints."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

from config import Settings, load_settings
from database import EmailDatabase
from email_service import (
    GmailIMAPClient,
    IMAPAuthError,
    IMAPConnectionError,
    IMAPServiceError,
    redact_secret,
)
from flask import Flask, Response, jsonify, request, stream_with_context
from flask_cors import CORS
from rag_engine import VALID_CATEGORIES, RAGEngine, RAGEngineError


def _sse_event(event: str, payload: dict[str, Any]) -> str:
    """Format a Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def create_app(
    settings: Settings | None = None,
    *,
    db: EmailDatabase | None = None,
    rag: RAGEngine | None = None,
) -> Flask:
    """Create and configure the Flask application."""
    cfg = settings or load_settings()
    email_db = db or EmailDatabase(cfg.database_path)
    rag_engine = rag or RAGEngine(cfg)

    app = Flask(__name__)
    app.config["SETTINGS"] = cfg
    app.config["EMAIL_DB"] = email_db
    app.config["RAG_ENGINE"] = rag_engine

    CORS(
        app,
        resources={r"/api/*": {"origins": [cfg.frontend_origin]}},
        supports_credentials=False,
    )

    @app.get("/api/health")
    def health():
        return jsonify(
            {
                "status": "ok",
                "embedding_model": cfg.embedding_model,
                "max_emails": cfg.max_emails,
                "max_query_chunks": cfg.max_query_chunks,
                "nvidia_key_configured": bool(rag_engine.get_active_api_key()),
                "indexed_emails": email_db.get_email_count(),
            }
        ), 200

    @app.get("/api/index")
    def index_emails_sse():
        gmail_address = (
            request.args.get("email") or request.headers.get("X-Gmail-Address") or ""
        ).strip()
        app_password = (
            request.args.get("app_password")
            or request.headers.get("X-Gmail-App-Password")
            or ""
        ).strip()
        api_key = (
            request.args.get("nvidia_api_key")
            or request.headers.get("X-NVIDIA-API-Key")
            or ""
        ).strip()

        if api_key:
            rag_engine.set_api_key(api_key)

        try:
            requested_max = int(request.args.get("max_emails", cfg.max_emails))
        except ValueError:
            requested_max = cfg.max_emails
        max_emails = max(1, min(requested_max, cfg.max_emails))

        try:
            batch_size = max(1, min(int(request.args.get("batch_size", 25)), 100))
        except ValueError:
            batch_size = 25

        since_date: datetime | None = None
        since_days_raw = request.args.get("since_days")
        if since_days_raw:
            try:
                days = max(1, min(int(since_days_raw), 3650))
                since_date = datetime.now(UTC) - timedelta(days=days)
            except ValueError:
                since_date = None

        def generate() -> Iterator[str]:
            if not gmail_address or not app_password:
                yield _sse_event(
                    "error",
                    {
                        "stage": "error",
                        "message": "Gmail address and Gmail App Password are required.",
                    },
                )
                return

            try:
                yield _sse_event(
                    "progress",
                    {
                        "stage": "collecting",
                        "percent": 10,
                        "message": "Connecting to Gmail IMAP over SSL...",
                    },
                )

                with GmailIMAPClient(gmail_address, app_password) as client:
                    uids = client.fetch_recent_uids(
                        max_emails=max_emails, since_date=since_date
                    )
                    if not uids:
                        yield _sse_event(
                            "ready",
                            {
                                "stage": "ready",
                                "percent": 100,
                                "message": "Inbox is empty. No emails to index.",
                                "new_emails": 0,
                                "skipped_duplicates": 0,
                                "total_indexed": email_db.get_email_count(),
                            },
                        )
                        return

                    existing_uids = email_db.get_existing_uids()
                    pending_count = sum(1 for uid in uids if uid not in existing_uids)
                    already_indexed = len(uids) - pending_count

                    yield _sse_event(
                        "progress",
                        {
                            "stage": "collecting",
                            "percent": 25,
                            "message": f"Found {len(uids)} emails ({pending_count} new, {already_indexed} already indexed).",
                        },
                    )

                    newly_inserted: list[dict[str, Any]] = []
                    skipped_dupes = already_indexed

                    for (
                        batch_records,
                        processed,
                        total,
                    ) in client.fetch_emails_in_batches(
                        uids, batch_size=batch_size, existing_uids=existing_uids
                    ):
                        inserted, skipped = email_db.insert_emails_batch(batch_records)
                        newly_inserted.extend(inserted)
                        skipped_dupes += skipped
                        pct = 25 + int((processed / max(total, 1)) * 45)
                        yield _sse_event(
                            "progress",
                            {
                                "stage": "processing",
                                "percent": pct,
                                "message": f"Processed {processed} of {total} new emails...",
                            },
                        )

                yield _sse_event(
                    "progress",
                    {
                        "stage": "indexing",
                        "percent": 75,
                        "message": f"Creating local vector embeddings for {len(newly_inserted)} new emails...",
                    },
                )

                chunks_added = rag_engine.index_emails(newly_inserted)
                total_count = email_db.get_email_count()

                yield _sse_event(
                    "ready",
                    {
                        "stage": "ready",
                        "percent": 100,
                        "message": f"Ready! Indexed {len(newly_inserted)} new emails ({chunks_added} chunks). Total stored: {total_count}.",
                        "new_emails": len(newly_inserted),
                        "chunks_added": chunks_added,
                        "skipped_duplicates": skipped_dupes,
                        "total_indexed": total_count,
                    },
                )
            except (IMAPAuthError, IMAPConnectionError, IMAPServiceError) as exc:
                safe_msg = redact_secret(str(exc), app_password)
                yield _sse_event("error", {"stage": "error", "message": safe_msg})
            except RAGEngineError as exc:
                safe_msg = redact_secret(str(exc), api_key)
                yield _sse_event("error", {"stage": "error", "message": safe_msg})
            except Exception as exc:  # noqa: BLE001
                safe_msg = redact_secret(redact_secret(str(exc), app_password), api_key)
                yield _sse_event(
                    "error",
                    {
                        "stage": "error",
                        "message": f"Unexpected indexing error: {safe_msg}",
                    },
                )

        return Response(
            stream_with_context(generate()),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    @app.post("/api/query")
    def query_emails():
        payload = request.get_json(silent=True) or {}
        question = str(payload.get("question") or "").strip()
        if not question:
            return jsonify({"error": "A non-empty 'question' is required."}), 400

        api_key = str(payload.get("nvidia_api_key") or "").strip() or None
        if api_key:
            rag_engine.set_api_key(api_key)

        sender_filter = str(payload.get("sender") or "").strip() or None
        top_k_raw = payload.get("top_k")
        top_k: int | None = None
        if top_k_raw is not None:
            try:
                top_k = max(1, min(int(top_k_raw), cfg.max_query_chunks))
            except (TypeError, ValueError):
                return jsonify({"error": "'top_k' must be a positive integer."}), 400

        total_emails = email_db.get_email_count()
        if total_emails == 0:
            return jsonify(
                {
                    "answer": "No emails have been indexed yet. Please index your Gmail inbox first.",
                    "sources": [],
                }
            ), 200

        try:
            result = rag_engine.answer_question(
                question,
                total_email_count=total_emails,
                api_key_override=api_key,
                top_k=top_k,
                sender_filter=sender_filter,
            )
            return jsonify(result), 200
        except RAGEngineError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/summarize")
    def summarize_emails():
        payload = request.get_json(silent=True) or {}
        api_key = str(payload.get("nvidia_api_key") or "").strip() or None
        if api_key:
            rag_engine.set_api_key(api_key)

        email_ids = payload.get("email_ids")
        if isinstance(email_ids, list) and email_ids:
            try:
                clean_ids = [int(i) for i in email_ids[:100]]
            except (TypeError, ValueError):
                return jsonify(
                    {"error": "'email_ids' must be a list of integers."}
                ), 400
            emails = email_db.get_emails_by_ids(clean_ids)
        else:
            try:
                count = max(1, min(int(payload.get("count", 15)), 100))
            except (TypeError, ValueError):
                return jsonify({"error": "'count' must be a positive integer."}), 400
            emails = email_db.get_recent_emails(limit=count)

        if not emails:
            return jsonify(
                {"summaries": [], "message": "No indexed emails found."}
            ), 200

        results: list[dict[str, Any]] = []
        try:
            for item in emails:
                summary = item.get("summary")
                if not summary:
                    summary = rag_engine.summarize_email(item, api_key_override=api_key)
                    email_db.update_summary(int(item["id"]), summary)
                results.append(
                    {
                        "id": item["id"],
                        "subject": item["subject"],
                        "sender": item["sender"],
                        "date": item["date"],
                        "summary": summary,
                    }
                )
        except RAGEngineError as exc:
            return jsonify({"error": str(exc)}), 400

        return jsonify({"summaries": results}), 200

    @app.post("/api/categories")
    def categorize_emails():
        payload = request.get_json(silent=True) or {}
        api_key = str(payload.get("nvidia_api_key") or "").strip() or None
        if api_key:
            rag_engine.set_api_key(api_key)

        try:
            count = max(1, min(int(payload.get("count", 25)), 100))
        except (TypeError, ValueError):
            return jsonify({"error": "'count' must be a positive integer."}), 400

        emails = email_db.get_recent_emails(limit=count)
        grouped: dict[str, list[dict[str, Any]]] = {cat: [] for cat in VALID_CATEGORIES}

        if not emails:
            return jsonify({"categories": grouped}), 200

        try:
            for item in emails:
                category = item.get("category")
                if category not in VALID_CATEGORIES:
                    category = rag_engine.categorize_email(
                        item, api_key_override=api_key
                    )
                    email_db.update_category(int(item["id"]), category)
                grouped[category].append(
                    {
                        "id": item["id"],
                        "subject": item["subject"],
                        "sender": item["sender"],
                        "date": item["date"],
                        "summary": item.get("summary"),
                    }
                )
        except RAGEngineError as exc:
            return jsonify({"error": str(exc)}), 400

        return jsonify({"categories": grouped}), 200

    return app


if __name__ == "__main__":
    runtime_settings = load_settings()
    flask_app = create_app(runtime_settings)
    flask_app.run(
        host=runtime_settings.flask_host,
        port=runtime_settings.flask_port,
        debug=False,
        threaded=True,
    )
