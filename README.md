# Local Email RAG Assistant

A local Retrieval-Augmented Generation (RAG) assistant for Gmail built with a **React 19** frontend and a **Python / Flask** backend. Emails are fetched over Gmail IMAP (SSL), stored locally in SQLite, embedded locally with Hugging Face `all-MiniLM-L6-v2` into ChromaDB, and queried using NVIDIA NIM's OpenAI-compatible Meta Llama chat-completions API.

> **Privacy Notice:** Email indexing, SQLite storage, and vector embeddings run locally on your machine. When you run queries, summaries, or categorization, relevant email excerpts are sent to the NVIDIA NIM API for inference. Gmail App Passwords are never written to SQLite, disk, or logs.

---

## Prerequisites

- **Python 3.10+**
- **Node.js 18+** and **npm**
- **Gmail account with 2-Step Verification enabled** and a generated **Gmail App Password** (Google Account → Security → 2-Step Verification → App passwords)
- **NVIDIA NIM API Key** (from NVIDIA Build / NGC)

---

## Configuration

Copy the example environment file in `backend/`:

```bash
cp backend/.env.example backend/.env