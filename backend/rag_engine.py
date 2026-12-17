"""LangChain, ChromaDB, and OpenAI-compatible LLM (NVIDIA NIM / Groq) RAG engine."""

from __future__ import annotations

import time
from typing import Any

from config import Settings
from email_service import redact_secret
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    OpenAI,
    RateLimitError,
)

NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
NVIDIA_DEFAULT_MODEL = "meta/llama-3.1-8b-instruct"

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_DEFAULT_MODEL = "openai/gpt-oss-120b"

VALID_CATEGORIES = ("Urgent", "Important", "Promotion", "Other")
LLM_TIMEOUT_SECONDS = 45.0
MAX_RETRIES = 3


class RAGEngineError(RuntimeError):
    """Raised when embedding, retrieval, or LLM inference fails."""


class RAGEngine:
    """Handles local document chunking, ChromaDB vector storage, and LLM inference."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.settings.chroma_path.mkdir(parents=True, exist_ok=True)
        self._runtime_api_key: str = settings.nvidia_api_key
        self._embeddings: HuggingFaceEmbeddings | None = None
        self._vectorstore: Chroma | None = None
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=800,
            chunk_overlap=150,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    def set_api_key(self, api_key: str) -> None:
        """Store the API key in memory only (never persisted to disk)."""
        cleaned = api_key.strip()
        if cleaned:
            self._runtime_api_key = cleaned

    def get_active_api_key(self, override_key: str | None = None) -> str:
        """Return the effective API key from override, memory, or environment."""
        if override_key and override_key.strip():
            return override_key.strip()
        return self._runtime_api_key or self.settings.nvidia_api_key

    def _get_embeddings(self) -> HuggingFaceEmbeddings:
        if self._embeddings is None:
            self._embeddings = HuggingFaceEmbeddings(
                model_name=self.settings.embedding_model,
                encode_kwargs={"normalize_embeddings": True},
            )
        return self._embeddings

    def _get_vectorstore(self) -> Chroma:
        if self._vectorstore is None:
            self._vectorstore = Chroma(
                collection_name="emails",
                embedding_function=self._get_embeddings(),
                persist_directory=str(self.settings.chroma_path),
            )
        return self._vectorstore

    def build_chunks_for_emails(
        self, emails: list[dict[str, Any]]
    ) -> tuple[list[Document], list[str]]:
        """Split email dicts into overlapping LangChain Documents with deterministic IDs."""
        documents: list[Document] = []
        chunk_ids: list[str] = []

        for item in emails:
            email_id = str(item.get("id", ""))
            uid = str(item.get("uid", ""))
            subject = str(item.get("subject") or "(No Subject)")
            sender = str(item.get("sender") or "Unknown Sender")
            date = str(item.get("date") or "")
            body = str(item.get("body") or "").strip()

            full_text = (
                f"Subject: {subject}\nFrom: {sender}\nDate: {date}\n\n{body}".strip()
            )
            chunks = self._splitter.split_text(full_text) or [full_text]

            for idx, chunk in enumerate(chunks):
                doc_id = f"email-{uid or email_id}-chunk-{idx}"
                documents.append(
                    Document(
                        page_content=chunk,
                        metadata={
                            "email_id": email_id,
                            "uid": uid,
                            "sender": sender,
                            "subject": subject,
                            "date": date,
                            "chunk_index": idx,
                        },
                    )
                )
                chunk_ids.append(doc_id)

        return documents, chunk_ids

    def index_emails(self, emails: list[dict[str, Any]]) -> int:
        """Embed and store email chunks in local ChromaDB. Returns chunk count."""
        if not emails:
            return 0
        documents, chunk_ids = self.build_chunks_for_emails(emails)
        if not documents:
            return 0

        vectorstore = self._get_vectorstore()
        # Add in batches to keep memory usage predictable
        batch_size = 64
        for start in range(0, len(documents), batch_size):
            vectorstore.add_documents(
                documents=documents[start : start + batch_size],
                ids=chunk_ids[start : start + batch_size],
            )
        return len(documents)

    def search_similar(
        self,
        question: str,
        *,
        k: int | None = None,
        sender_filter: str | None = None,
    ) -> list[Document]:
        """Retrieve top-k relevant email chunks from ChromaDB."""
        top_k = k or self.settings.max_query_chunks
        top_k = max(1, min(top_k, self.settings.max_query_chunks))
        vectorstore = self._get_vectorstore()

        search_kwargs: dict[str, Any] = {"k": top_k}
        if sender_filter and sender_filter.strip():
            search_kwargs["filter"] = {"sender": sender_filter.strip()}

        return vectorstore.similarity_search(question, **search_kwargs)

    def _resolve_client_and_model(self, api_key: str) -> tuple[OpenAI, str]:
        """Build an OpenAI-compatible client for NVIDIA NIM or Groq."""
        if not api_key:
            raise RAGEngineError(
                "API key is missing. Provide your NVIDIA (or Groq) API key in the UI or backend/.env."
            )

        if api_key.startswith("gsk_"):
            base_url = GROQ_BASE_URL
            model = GROQ_DEFAULT_MODEL
        else:
            base_url = NVIDIA_BASE_URL
            model = NVIDIA_DEFAULT_MODEL

        client = OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=LLM_TIMEOUT_SECONDS,
        )
        return client, model

    def _call_llm_with_retry(
        self,
        messages: list[dict[str, str]],
        *,
        api_key: str,
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> str:
        """Call chat completions with exponential backoff on transient errors."""
        client, model = self._resolve_client_and_model(api_key)
        last_error: Exception | None = None

        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if model.startswith("openai/gpt-oss"):
            kwargs["reasoning_effort"] = "low"

        for attempt in range(MAX_RETRIES):
            try:
                response = client.chat.completions.create(**kwargs)
                content = (
                    response.choices[0].message.content if response.choices else ""
                )
                return (content or "").strip()
            except (RateLimitError, APITimeoutError, APIConnectionError) as exc:
                last_error = exc
                if attempt < MAX_RETRIES - 1:
                    time.sleep(2**attempt)
            except APIStatusError as exc:
                safe_msg = redact_secret(str(exc), api_key)
                if exc.status_code in (401, 403):
                    raise RAGEngineError(
                        "Invalid API key. Please check your NVIDIA/Groq API key."
                    ) from exc
                if exc.status_code >= 500 and attempt < MAX_RETRIES - 1:
                    last_error = exc
                    time.sleep(2**attempt)
                else:
                    raise RAGEngineError(
                        f"LLM API error ({exc.status_code}): {safe_msg}"
                    ) from exc

        safe_msg = redact_secret(str(last_error), api_key)
        raise RAGEngineError(
            f"LLM request failed after {MAX_RETRIES} attempts: {safe_msg}"
        )

    def answer_question(
        self,
        question: str,
        *,
        total_email_count: int,
        api_key_override: str | None = None,
        top_k: int | None = None,
        sender_filter: str | None = None,
    ) -> dict[str, Any]:
        """Run RAG retrieval and generate a grounded Markdown answer with sources."""
        api_key = self.get_active_api_key(api_key_override)
        docs = self.search_similar(question, k=top_k, sender_filter=sender_filter)

        sources: list[dict[str, str]] = []
        seen_ids: set[str] = set()
        context_blocks: list[str] = []

        for idx, doc in enumerate(docs, start=1):
            meta = doc.metadata or {}
            email_id = str(meta.get("email_id") or meta.get("uid") or idx)
            subject = str(meta.get("subject") or "(No Subject)")
            sender = str(meta.get("sender") or "Unknown Sender")
            date = str(meta.get("date") or "")

            context_blocks.append(
                f"[Email {idx}] (ID: {email_id} | From: {sender} | Date: {date} | Subject: {subject})\n"
                f"{doc.page_content}"
            )
            if email_id not in seen_ids:
                seen_ids.add(email_id)
                sources.append(
                    {
                        "email_id": email_id,
                        "sender": sender,
                        "subject": subject,
                        "date": date,
                    }
                )

        context_text = (
            "\n\n---\n\n".join(context_blocks)
            if context_blocks
            else "No matching emails found."
        )

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a helpful local Email RAG Assistant. Answer the user's question "
                    "using ONLY the provided email context and metadata. Format your answer "
                    "clearly in Markdown. If the emails do not contain enough information, "
                    "say so plainly. Total indexed emails in the database: "
                    f"{total_email_count}."
                ),
            },
            {
                "role": "user",
                "content": f"Email Context:\n{context_text}\n\nQuestion: {question}",
            },
        ]

        answer = self._call_llm_with_retry(messages, api_key=api_key, temperature=0.2)
        return {"answer": answer, "sources": sources}

    def summarize_email(
        self, email_item: dict[str, Any], *, api_key_override: str | None = None
    ) -> str:
        """Generate a concise one-line summary for a single email."""
        api_key = self.get_active_api_key(api_key_override)
        subject = email_item.get("subject") or "(No Subject)"
        sender = email_item.get("sender") or "Unknown"
        body_preview = (email_item.get("body") or "")[:1500]

        messages = [
            {
                "role": "system",
                "content": "Summarize the email in a single concise sentence (max 25 words). Return only the summary.",
            },
            {
                "role": "user",
                "content": f"From: {sender}\nSubject: {subject}\nBody:\n{body_preview}",
            },
        ]
        return self._call_llm_with_retry(
            messages, api_key=api_key, temperature=0.1, max_tokens=80
        )

    def categorize_email(
        self, email_item: dict[str, Any], *, api_key_override: str | None = None
    ) -> str:
        """Classify an email into Urgent, Important, Promotion, or Other."""
        api_key = self.get_active_api_key(api_key_override)
        subject = email_item.get("subject") or "(No Subject)"
        sender = email_item.get("sender") or "Unknown"
        body_preview = (email_item.get("body") or "")[:800]

        messages = [
            {
                "role": "system",
                "content": (
                    "Classify the email into exactly ONE of these four categories:\n"
                    "- Urgent: expiring API keys/passwords, security alerts, immediate action needed, "
                    "deadlines, or time-sensitive account/billing warnings.\n"
                    "- Important: direct human/personal replies (e.g., Reddit/comment replies), "
                    "interview prep or specific job opportunities, account/service notices.\n"
                    "- Promotion: marketing, sales, IPO/mutual fund/SIP offers, bank loan offers, "
                    "newsletters, and promotional campaigns.\n"
                    "- Other: generic automated notifications that do not fit the above.\n"
                    "Reply with ONLY the single category word: Urgent, Important, Promotion, or Other."
                ),
            },
            {
                "role": "user",
                "content": f"From: {sender}\nSubject: {subject}\nPreview:\n{body_preview}",
            },
        ]
        raw = self._call_llm_with_retry(
            messages, api_key=api_key, temperature=0.0, max_tokens=256
        )
        for category in VALID_CATEGORIES:
            if category.lower() in raw.lower():
                return category
        return "Other"
