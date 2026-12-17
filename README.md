# Local Email RAG Assistant

A privacy-first local Email Retrieval-Augmented Generation (RAG) assistant built with **React 19**, **Python Flask**, **SQLite**, **ChromaDB**, **Hugging Face (`all-MiniLM-L6-v2`)**, and **NVIDIA NIM / Groq** OpenAI-compatible inference.

## Features

- **Local-First Indexing:** Fetches Gmail messages over SSL IMAP (`imap.gmail.com:993`), cleans HTML/signatures/emojis, stores metadata in SQLite (WAL mode with UID and Message-ID deduplication), and creates local vector embeddings in ChromaDB.
- **Live SSE Progress:** Streams real-time indexing stages (*Collecting → Processing → Creating vector index → Ready*) while passing credentials in HTTP headers rather than URL query strings.
- **Grounded Chat Q&A:** Retrieves top-k relevant email chunks from ChromaDB and renders Markdown answers with source email citations.
- **Cached Summaries & Categories:** Generates one-line email summaries and classifies emails into **Urgent**, **Important**, **Promotion**, and **Other**, caching results in SQLite.

## Project Structure

```text
email-rag-assistant/
├── backend/
│   ├── app.py                # Flask REST & SSE endpoints
│   ├── config.py             # Environment validation
│   ├── database.py           # SQLite storage & deduplication
│   ├── email_service.py      # Gmail SSL IMAP & MIME/HTML parser
│   ├── rag_engine.py         # LangChain, ChromaDB & LLM client
│   ├── seed_sample_data.py   # Optional offline sample seeder
│   ├── requirements.txt
│   ├── .env.example
│   └── tests/                # Pytest suite
│       ├── test_api.py
│       ├── test_database.py
│       └── test_email_service.py
├── frontend/
│   ├── public/
│   ├── package.json
│   └── src/
│       ├── api.js            # REST & SSE client
│       ├── App.js
│       ├── App.css
│       └── components/
│           ├── CredentialsPanel.js
│           ├── ProgressTracker.js
│           ├── ChatWindow.js
│           └── InsightsPanel.js
├── .gitignore
└── README.md
```

## Prerequisites

- **Python 3.12** (recommended for `chromadb` / `onnxruntime` on Windows)
- **Node.js 18+** and **npm**
- A **Gmail App Password** (requires Google 2-Step Verification)
- An **NVIDIA NIM** (`nvapi-...`) or **Groq** (`gsk_...`) API key

## Quick Start (Windows PowerShell)

### 1. Backend Setup

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` and add your `NVIDIA_API_KEY` (supports both NVIDIA `nvapi-...` and Groq `gsk_...` keys). Then start Flask:

```powershell
python app.py
```

### 2. Frontend Setup

Open a second PowerShell terminal:

```powershell
cd frontend
npm install
npm start
```

Open **http://localhost:3000** in your browser.

### 3. Optional: Seed Sample Data (No Gmail Required)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python seed_sample_data.py
```

## Environment Variables (`backend/.env`)

| Variable | Description | Default |
| :--- | :--- | :--- |
| `NVIDIA_API_KEY` | NVIDIA NIM (`nvapi-...`) or Groq (`gsk_...`) API key | *(optional if provided in UI)* |
| `EMBEDDING_MODEL` | Local Hugging Face sentence-transformers model | `sentence-transformers/all-MiniLM-L6-v2` |
| `FLASK_HOST` | Flask bind host | `127.0.0.1` |
| `FLASK_PORT` | Flask bind port | `5000` |
| `DATABASE_PATH` | Path to local SQLite database | `./data/emails.db` |
| `CHROMA_PATH` | Path to local ChromaDB persistence directory | `./data/chroma_db` |
| `MAX_EMAILS` | Maximum emails fetched per indexing run | `200` |
| `MAX_QUERY_CHUNKS` | Maximum ChromaDB chunks sent to LLM per query | `6` |
| `FRONTEND_ORIGIN` | Allowed CORS origin for the React app | `http://localhost:3000` |

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Health check, config status, and indexed email count |
| `GET` | `/api/index` | SSE stream for Gmail IMAP fetching, SQLite storage, and Chroma indexing |
| `POST` | `/api/query` | Semantic search + Markdown RAG answer with sources |
| `POST` | `/api/summarize` | Generate and cache one-line summaries for recent emails |
| `POST` | `/api/categories` | Classify and cache recent emails into Urgent / Important / Promotion / Other |

## Running Tests

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest -v
```

## Privacy & Security

- Emails and vector embeddings stay on your local machine (`backend/data/`).
- Only the top-k retrieved excerpts for your current question (or preview text for summaries/categories) are sent to the configured LLM API.
- Gmail App Passwords are sent via HTTP headers, redacted from error messages, and never written to disk.