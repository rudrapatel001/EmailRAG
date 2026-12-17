"""Unit tests for MIME parsing, HTML cleaning, and secret redaction."""

from __future__ import annotations

from email_service import (
    clean_email_body,
    decode_mime_header,
    parse_raw_email,
    redact_secret,
)


def test_decode_mime_header() -> None:
    encoded = "=?utf-8?B?UHJvamVjdCBBcG9sbG8=?="
    assert decode_mime_header(encoded) == "Project Apollo"


def test_parse_raw_html_email_strips_scripts_and_signatures() -> None:
    raw = (
        b"From: Alice <alice@example.com>\r\n"
        b"To: Bob <bob@example.com>\r\n"
        b"Subject: =?utf-8?B?V2Vla2x5IFN5bmM=?=\r\n"
        b"Date: Thu, 17 Dec 2026 09:00:00 +0000\r\n"
        b"Message-ID: <sync-1@example.com>\r\n"
        b"Content-Type: text/html; charset=utf-8\r\n\r\n"
        b"<html><body><script>alert('x')</script>"
        b"<p>Agenda: Q4 metrics review.</p>"
        b"<p>-- <br>Sent from my iPhone</p></body></html>"
    )
    record = parse_raw_email(raw, uid="42")
    assert record.uid == "42"
    assert record.subject == "Weekly Sync"
    assert "Agenda: Q4 metrics review." in record.body
    assert "alert" not in record.body
    assert "Sent from my iPhone" not in record.body


def test_clean_email_body_removes_emojis() -> None:
    cleaned = clean_email_body("Hello team 🚀🔥\n\nLaunch day!")
    assert "🚀" not in cleaned
    assert "Hello team" in cleaned


def test_redact_secret() -> None:
    msg = "Login failed for password super-secret-pass"
    assert (
        redact_secret(msg, "super-secret-pass")
        == "Login failed for password [REDACTED]"
    )
