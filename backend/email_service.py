"""Gmail IMAP fetching, MIME parsing, and text cleaning service."""

from __future__ import annotations

import email
import imaplib
import re
import ssl
from collections.abc import Iterator
from datetime import UTC, datetime
from email.header import decode_header
from email.message import Message
from email.utils import parsedate_to_datetime
from typing import Self

from bs4 import BeautifulSoup
from database import EmailRecord

GMAIL_IMAP_HOST = "imap.gmail.com"
GMAIL_IMAP_PORT = 993
DEFAULT_IMAP_TIMEOUT = 30
MAX_BODY_CHARS = 20_000

_EMOJI_PATTERN = re.compile(
    "["
    "\U0001f600-\U0001f64f"  # emoticons
    "\U0001f300-\U0001f5ff"  # symbols & pictographs
    "\U0001f680-\U0001f6ff"  # transport & map symbols
    "\U0001f1e0-\U0001f1ff"  # flags
    "\U00002702-\U000027b0"
    "\U000024c2-\U0001f251"
    "\U0001f900-\U0001f9ff"
    "\U0001fa70-\U0001faff"
    "]+",
    flags=re.UNICODE,
)

_SIGNATURE_PATTERNS = [
    re.compile(r"(?m)^--\s*$.*", flags=re.DOTALL),
    re.compile(
        r"(?im)^sent from my (iphone|ipad|android|mobile|galaxy).*$", flags=re.DOTALL
    ),
    re.compile(r"(?im)^get outlook for (ios|android).*$", flags=re.DOTALL),
]

_BOILERPLATE_PATTERNS = [
    re.compile(r"(?i)unsubscribe\s*(here|now)?\s*:?.*"),
    re.compile(r"(?i)view this email in your browser.*"),
    re.compile(r"(?i)this email and any attachments are confidential.*"),
]


class IMAPServiceError(RuntimeError):
    """Base error for IMAP operations."""


class IMAPAuthError(IMAPServiceError):
    """Raised when Gmail IMAP authentication fails."""


class IMAPConnectionError(IMAPServiceError):
    """Raised when connecting to Gmail IMAP fails or times out."""


def redact_secret(text: str, secret: str) -> str:
    """Remove any occurrence of a secret credential from error/log text."""
    if not secret:
        return text
    return text.replace(secret, "[REDACTED]")


def decode_mime_header(value: str | None) -> str:
    """Safely decode RFC 2047 encoded email headers (Subject, From, To)."""
    if not value:
        return ""
    parts: list[str] = []
    for chunk, charset in decode_header(value):
        if isinstance(chunk, bytes):
            encoding = charset or "utf-8"
            try:
                parts.append(chunk.decode(encoding, errors="replace"))
            except LookupError:
                parts.append(chunk.decode("utf-8", errors="replace"))
        else:
            parts.append(str(chunk))
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def html_to_clean_text(html_content: str) -> str:
    """Convert HTML email content to plain text, stripping scripts and styles."""
    if not html_content:
        return ""
    soup = BeautifulSoup(html_content, "html.parser")
    for tag in soup(["script", "style", "noscript", "head", "meta", "link"]):
        tag.decompose()
    return soup.get_text(separator="\n")


def clean_email_body(
    text: str,
    *,
    remove_emojis: bool = True,
    max_chars: int = MAX_BODY_CHARS,
) -> str:
    """Remove signatures, boilerplate, excessive whitespace, and optional emojis."""
    if not text:
        return ""

    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")

    for pattern in _SIGNATURE_PATTERNS:
        cleaned = pattern.sub("", cleaned)

    for pattern in _BOILERPLATE_PATTERNS:
        cleaned = pattern.sub("", cleaned)

    if remove_emojis:
        cleaned = _EMOJI_PATTERN.sub("", cleaned)

    # Collapse excessive spaces and blank lines
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in cleaned.split("\n")]
    cleaned = "\n".join(line for line in lines if line)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()

    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rstrip() + "..."
    return cleaned


def normalize_email_date(raw_date: str | None) -> str:
    """Convert an email Date header into an ISO-8601 UTC timestamp string."""
    if not raw_date:
        return ""
    try:
        dt = parsedate_to_datetime(raw_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC).isoformat()
    except (TypeError, ValueError, IndexError):
        return raw_date.strip()


def _extract_body_from_message(msg: Message) -> str:
    """Extract plain text from a MIME message, falling back to cleaned HTML."""
    plain_parts: list[str] = []
    html_parts: list[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            content_disposition = (part.get("Content-Disposition") or "").lower()
            if "attachment" in content_disposition:
                continue

            content_type = part.get_content_type()
            payload = part.get_payload(decode=True)
            if payload is None:
                continue

            charset = part.get_content_charset() or "utf-8"
            try:
                decoded = payload.decode(charset, errors="replace")
            except LookupError:
                decoded = payload.decode("utf-8", errors="replace")

            if content_type == "text/plain":
                plain_parts.append(decoded)
            elif content_type == "text/html":
                html_parts.append(decoded)
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            charset = msg.get_content_charset() or "utf-8"
            try:
                decoded = payload.decode(charset, errors="replace")
            except LookupError:
                decoded = payload.decode("utf-8", errors="replace")

            if msg.get_content_type() == "text/html":
                html_parts.append(decoded)
            else:
                plain_parts.append(decoded)

    if plain_parts:
        raw_text = "\n".join(plain_parts)
    elif html_parts:
        raw_text = "\n".join(html_to_clean_text(h) for h in html_parts)
    else:
        raw_text = ""

    return clean_email_body(raw_text)


def parse_raw_email(raw_bytes: bytes, uid: str) -> EmailRecord:
    """Parse raw RFC 822 email bytes into a clean EmailRecord."""
    msg = email.message_from_bytes(raw_bytes)

    subject = decode_mime_header(msg.get("Subject")) or "(No Subject)"
    sender = decode_mime_header(msg.get("From")) or "Unknown Sender"
    recipients = decode_mime_header(msg.get("To"))
    message_id = (msg.get("Message-ID") or "").strip()
    date_iso = normalize_email_date(msg.get("Date"))
    body = _extract_body_from_message(msg)

    safe_headers = {
        key: decode_mime_header(msg.get(key))
        for key in ("From", "To", "Cc", "Subject", "Date", "Message-ID", "Reply-To")
        if msg.get(key)
    }

    return EmailRecord(
        uid=str(uid),
        message_id=message_id,
        sender=sender,
        recipients=recipients,
        subject=subject,
        date=date_iso,
        body=body,
        raw_headers=safe_headers,
    )


class GmailIMAPClient:
    """SSL IMAP client for fetching Gmail messages safely."""

    def __init__(
        self,
        email_address: str,
        app_password: str,
        *,
        host: str = GMAIL_IMAP_HOST,
        port: int = GMAIL_IMAP_PORT,
        timeout: int = DEFAULT_IMAP_TIMEOUT,
    ) -> None:
        self.email_address = email_address.strip()
        self._app_password = app_password.strip()
        self.host = host
        self.port = port
        self.timeout = timeout
        self._conn: imaplib.IMAP4_SSL | None = None

    def __enter__(self) -> Self:
        self.connect_and_validate()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def connect_and_validate(self) -> None:
        """Connect over SSL, authenticate with Gmail App Password, and select INBOX."""
        if not self.email_address or not self._app_password:
            raise IMAPAuthError("Gmail address and Gmail App Password are required.")

        ssl_context = ssl.create_default_context()
        try:
            self._conn = imaplib.IMAP4_SSL(
                self.host,
                self.port,
                ssl_context=ssl_context,
                timeout=self.timeout,
            )
            status, _ = self._conn.login(self.email_address, self._app_password)
            if status != "OK":
                raise IMAPAuthError(
                    "Gmail login failed. Ensure 2FA is enabled and you are using a valid App Password."
                )
            sel_status, _ = self._conn.select("INBOX", readonly=True)
            if sel_status != "OK":
                raise IMAPConnectionError("Unable to open Gmail INBOX.")
        except imaplib.IMAP4.error as exc:
            self.close()
            safe_msg = redact_secret(str(exc), self._app_password)
            raise IMAPAuthError(
                f"Gmail IMAP authentication failed. Verify 2FA and your App Password. ({safe_msg})"
            ) from exc
        except TimeoutError as exc:
            self.close()
            raise IMAPConnectionError(
                "Timed out while connecting to imap.gmail.com."
            ) from exc
        except (OSError, ssl.SSLError) as exc:
            self.close()
            safe_msg = redact_secret(str(exc), self._app_password)
            raise IMAPConnectionError(
                f"Network error connecting to Gmail IMAP: {safe_msg}"
            ) from exc

    def close(self) -> None:
        """Close the IMAP connection cleanly."""
        if self._conn is not None:
            try:
                self._conn.logout()
            except (imaplib.IMAP4.error, OSError):
                pass
            finally:
                self._conn = None

    def fetch_recent_uids(
        self,
        max_emails: int = 100,
        since_date: datetime | None = None,
    ) -> list[str]:
        """Return up to `max_emails` most recent IMAP UIDs (newest first)."""
        if self._conn is None:
            raise IMAPConnectionError("IMAP client is not connected.")

        criteria = "ALL"
        if since_date is not None:
            criteria = f'(SINCE "{since_date.strftime("%d-%b-%Y")}")'

        try:
            status, data = self._conn.uid("search", None, criteria)
        except (imaplib.IMAP4.error, OSError, TimeoutError) as exc:
            safe_msg = redact_secret(str(exc), self._app_password)
            raise IMAPConnectionError(
                f"Failed to search Gmail INBOX: {safe_msg}"
            ) from exc

        if status != "OK" or not data or not data[0]:
            return []

        all_uids = data[0].decode("utf-8", errors="ignore").split()
        if not all_uids:
            return []

        # Newest UIDs are at the end; reverse and slice to max_emails
        return list(reversed(all_uids[-max_emails:]))

    def fetch_emails_in_batches(
        self,
        uids: list[str],
        *,
        batch_size: int = 25,
        existing_uids: set[str] | None = None,
    ) -> Iterator[tuple[list[EmailRecord], int, int]]:
        """Yield parsed EmailRecord batches for UIDs not already in `existing_uids`.

        Yields:
            (batch_records, processed_count, total_to_fetch)
        """
        if self._conn is None:
            raise IMAPConnectionError("IMAP client is not connected.")

        skip = existing_uids or set()
        pending_uids = [uid for uid in uids if uid not in skip]
        total = len(pending_uids)
        if total == 0:
            return

        processed = 0
        safe_batch = max(1, min(batch_size, 100))

        for start in range(0, total, safe_batch):
            chunk_uids = pending_uids[start : start + safe_batch]
            uid_sequence = ",".join(chunk_uids)

            try:
                status, response = self._conn.uid("fetch", uid_sequence, "(RFC822)")
            except (imaplib.IMAP4.error, OSError, TimeoutError) as exc:
                safe_msg = redact_secret(str(exc), self._app_password)
                raise IMAPConnectionError(
                    f"Failed to fetch email batch from Gmail: {safe_msg}"
                ) from exc

            batch_records: list[EmailRecord] = []
            if status == "OK" and response:
                for item in response:
                    if not isinstance(item, tuple) or len(item) < 2:
                        continue
                    header_bytes, raw_email = item[0], item[1]
                    if not isinstance(raw_email, bytes):
                        continue
                    uid_match = re.search(rb"UID\s+(\d+)", header_bytes or b"")
                    parsed_uid = (
                        uid_match.group(1).decode("ascii")
                        if uid_match
                        else chunk_uids[min(len(batch_records), len(chunk_uids) - 1)]
                    )
                    batch_records.append(parse_raw_email(raw_email, parsed_uid))

            processed += len(chunk_uids)
            yield batch_records, processed, total
