<<<<<<< HEAD
﻿# EduSolve AI

EduSolve AI is a Streamlit study companion for students. It provides an AI tutor, subject-focused learning, saved conversations, and question answering over uploaded PDFs. Student accounts and study data are stored locally in SQLite, files are kept in the configured uploads folder, and PDF search indexes are stored locally in ChromaDB.

## Contents

- [What the app does](#what-the-app-does)
- [Technology stack](#technology-stack)
- [Architecture and data flow](#architecture-and-data-flow)
- [Project layout](#project-layout)
- [Run locally](#run-locally)
- [Configuration](#configuration)
- [Data and privacy](#data-and-privacy)
- [Known limitations](#known-limitations)
- [Troubleshooting](#troubleshooting)

## What the app does

### Opening animation and accounts

A full-screen drone light show introduces EduSolve AI. The animation runs in the browser using the supplied local assets and embedded photo. It continues to sign-in after its opening sequence, or the **Continue to EduSolve** button skips ahead. Sign in to an existing account or create an account with a name, email, and password.

Passwords are hashed with bcrypt before they are saved. The app supports English, Kannada, and Hindi. Each account can save its language, dark or light theme, and preferred Gemini model.

### Dashboard

The dashboard summarizes questions, subjects explored, uploaded documents, conversations, today's learning activity, and streaks. It also provides a way to continue the most recent conversation, revisit recent subjects, and start from suggested questions.

### AI tutor

Ask questions in a general conversation or select one of these subjects for focused help:

- Python programming
- Java programming
- Database management (DBMS)
- SQL
- Data structures
- Operating systems
- Computer networks
- Artificial intelligence
- Machine learning
- Software engineering

Tutor responses stream into the chat. Conversation titles, messages, subject, and language are saved so a student can reopen or continue a conversation later. Follow-up actions can ask the tutor to simplify an explanation, give an example, or create a quiz.

### Study materials and PDF questions

Upload a selectable-text PDF to create a private study document. EduSolve extracts text page by page, splits it into chunks, creates local embeddings, and indexes those chunks for semantic search. Ask a question about a document to retrieve relevant passages and send them to the tutor. Document answers are restricted to the retrieved context and include page references when available.

The materials library supports searching, duplicate detection, asking questions, and removing a document and its search index. The upload limit defaults to 20 MB and can be changed with `MAX_UPLOAD_MB`.

### Subjects, history, and settings

- **Subjects:** browse the ten subject areas and open a focused tutor conversation.
- **History:** search previous conversations, continue one, or delete it.
- **Settings:** update profile preferences, interface language, theme, and default Gemini model.

## Technology stack

| Area | Technology | Use |
| --- | --- | --- |
| User interface | Python, Streamlit | Pages, forms, chat, file upload, session state, and custom UI |
| Opening animation | HTML, CSS, JavaScript, Canvas | Full-screen browser animation, bundled in a Streamlit Components v2 frame |
| AI tutoring | Google Gemini Developer API, `google-genai` | Streaming academic answers and document-grounded responses |
| Accounts | `bcrypt` | Password hashing and verification |
| Relational storage | SQLite | Accounts, preferences, conversations, messages, and document metadata |
| PDF extraction | `pypdf` | Extract selectable text and page numbers from uploaded PDFs |
| Semantic search | ChromaDB | Persist and retrieve per-user document chunks |
| Embeddings | Sentence Transformers, `all-MiniLM-L6-v2` | Create local vectors for document chunks and questions |
| Configuration | `python-dotenv` | Load local values from `.env` |

Python dependencies are listed in [`requirements.txt`](requirements.txt). The Streamlit app uses `st.components.v2` for the opening animation, so use a Streamlit release that provides Components v2.

## Architecture and data flow

```mermaid
flowchart TD
    Browser[Student browser] --> UI[Streamlit app.py]
    UI --> Auth[authentication/auth_service.py]
    Auth --> DB[(SQLite database)]
    UI --> Chat[gemini.py]
    Chat --> Gemini[Google Gemini API]
    UI --> Upload[PDF upload and extraction]
    Upload --> Files[Local uploads folder]
    Upload --> Embed[Sentence Transformers embeddings]
    Embed --> Chroma[(ChromaDB vector store)]
    UI --> Search[PDF semantic search]
    Search --> Chroma
    Search --> Chat
    UI --> Animation[drone_show.py and browser canvas]
```

### Tutor request

1. The app loads the signed-in student's conversation history from SQLite.
2. It sends the messages, selected subject, response language, and configured model to `gemini.py`.
3. `gemini.py` builds the tutor instructions and streams Gemini output to the chat.
4. After a successful response, the user and assistant messages are saved in SQLite.

### PDF question

1. The app checks the upload size and calculates a SHA-256 hash to detect duplicates for that account.
2. `services/pdf_processor.py` extracts selectable text and page numbers with `pypdf`.
3. `rag/vector_store.py` splits the extracted text into chunks and asks `services/embedding_service.py` to create normalized embeddings with `all-MiniLM-L6-v2`.
4. Chunks and page/document metadata are stored in a Chroma collection for that student.
5. A question is embedded and matched against that document's chunks. Up to five relevant passages are added to a document-specific Gemini request.
6. SQLite holds the document record; the original PDF and vector index are stored separately on disk.

### Main modules

- `app.py` owns the Streamlit interface, page routing, session state, and orchestration.
- `authentication/auth_service.py` validates registration details and handles bcrypt password checks.
- `database/db.py` defines and accesses the SQLite schema.
- `gemini.py` contains Gemini request construction, streaming, and error handling.
- `services/pdf_processor.py` extracts PDF text and provides page-aware chunking helpers.
- `services/embedding_service.py` loads and caches the local Sentence Transformers model.
- `rag/vector_store.py` manages Chroma collections, indexing, retrieval, and deletion.
- `i18n/__init__.py` provides English, Kannada, and Hindi catalogs and language helpers.
- `drone_show.py` assembles the supplied animation assets for Streamlit Components v2.

## Project layout

```text
.
├── app.py                    # Streamlit entry point and page UI
├── drone_show.py             # Intro animation component
├── gemini.py                 # Gemini client and streaming tutor
├── requirements.txt          # Python dependencies
├── test_gemini.py            # Optional live Gemini API smoke check
├── authentication/
│   └── auth_service.py       # Registration and password verification
├── config/
│   └── settings.py           # Environment-backed configuration
├── database/
│   └── db.py                 # SQLite schema and data access
├── i18n/
│   └── __init__.py           # Language catalogs and translation helpers
├── rag/
│   └── vector_store.py       # Chroma indexing and retrieval
├── services/
│   ├── embedding_service.py  # Cached local embedding model
│   ├── gemini_service.py     # Compatibility re-export
│   └── pdf_processor.py      # PDF text extraction
├── assets/
│   ├── style.css             # EduSolve interface styles
│   └── drone_show/           # Supplied HTML, CSS, JS, and embedded photo
├── .streamlit/config.toml    # Streamlit theme defaults
├── .env.example              # Example local configuration
├── data/                     # SQLite database (created/used at runtime)
├── uploads/                  # Original uploaded PDFs (created at runtime)
└── vectorstore/              # Persistent ChromaDB files (created at runtime)
```

Runtime folders may already exist in a checkout; they contain local data and are excluded from version control.

## Run locally

### Requirements

- Python and `pip`
- A Gemini API key for AI tutoring
- Internet access for Gemini requests
- Internet access the first time PDF search loads the `all-MiniLM-L6-v2` embedding model; the model is cached locally afterward

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `.env`, set `GEMINI_API_KEY` to a key from Google AI Studio, then start the app:

```powershell
streamlit run app.py
```

Streamlit prints a local URL in the terminal and usually opens it in the browser. Keep the terminal running while using the app.

### macOS or Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Set `GEMINI_API_KEY` in `.env`, then run:

```bash
streamlit run app.py
```

## Configuration

The app reads `.env` from the project root. Available settings are:

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | empty | API key used for Gemini requests; required for AI features |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Default model; it must be enabled for the API key |
| `DATABASE_PATH` | `data/edusolve.db` | SQLite database location |
| `UPLOAD_DIR` | `uploads` | Location for uploaded PDF files |
| `VECTORSTORE_DIR` | `vectorstore` | Persistent ChromaDB location |
| `MAX_UPLOAD_MB` | `20` | Maximum PDF upload size in megabytes |

Example:

```dotenv
GEMINI_API_KEY=your_google_ai_studio_key
GEMINI_MODEL=gemini-3.5-flash-lite
DATABASE_PATH=data/edusolve.db
UPLOAD_DIR=uploads
VECTORSTORE_DIR=vectorstore
MAX_UPLOAD_MB=20
```

The app initializes the SQLite schema and creates the upload and vector-store directories as needed. Each account's language, theme, and model preference are stored in SQLite. The Settings page offers the saved model, configured default, and a few built-in Gemini model choices; availability depends on the API key and current Google AI Studio access.

To check Gemini connectivity manually, run `python test_gemini.py`. This makes a real API request and requires a valid key, network access, and available quota.

## Data and privacy

- Passwords are stored as bcrypt hashes, not plain text.
- Student profiles, preferences, conversation history, and document metadata are stored in the configured SQLite database.
- Uploaded PDFs are saved under the configured upload directory, separated by student ID. Their text chunks and embeddings are stored in a student-specific Chroma collection.
- PDF parsing and embeddings run locally. To answer a PDF question, retrieved passages and the question are sent to Gemini. Tutor conversations are also sent to Gemini to generate answers.
- The opening animation's embedded portrait is served as a local project asset; it is not uploaded as a student file.
- `.env` contains secrets and should not be committed. Runtime data folders are excluded by `.gitignore` by default.

Back up the SQLite database, upload directory, and vector-store directory together if you need to preserve user accounts and study materials. Protect these paths as private student data.

## Known limitations

- PDF support is for selectable text. Scanned/image-only documents need OCR, which is not implemented.
- The PDF parser tries an empty password for encrypted PDFs; password-protected files may not be readable.
- AI features need a working Gemini API key and available quota. Model access can differ by key or account.
- The first PDF indexing operation downloads the embedding model if it is not already cached.
- The app is a local Streamlit project; it does not include a separate production deployment, email verification, or password-reset flow.

## Troubleshooting

| Issue | Check |
| --- | --- |
| AI tutor says no API key is configured | Add `GEMINI_API_KEY` to the root `.env` file and restart Streamlit. |
| Gemini rejects the model | Set `GEMINI_MODEL` to a model enabled for the configured key, or choose an available model in Settings. |
| Gemini reports quota or connection errors | Check API quota, network access, firewall settings, and Google AI Studio status for the key. |
| PDF upload cannot be processed | Confirm it is a valid, selectable-text PDF and is within `MAX_UPLOAD_MB`. Scanned pages are not OCR'd. |
| First PDF indexing takes time or fails offline | Allow the initial `all-MiniLM-L6-v2` download, then retry. |
| Existing local data is not appearing | Confirm `DATABASE_PATH`, `UPLOAD_DIR`, and `VECTORSTORE_DIR` point to the same locations used previously. |

## Add another interface language

1. Add the language code and display name to `LANGUAGES` in `i18n/__init__.py`.
2. Add a translation catalog with the same keys as `_EN` and include it in `_CATALOG`. The `t()` helper falls back to English and logs a warning when a key is missing.
3. Add the font family in `assets/style.css` under the `.edu-theme[data-language="<code>"]` selector if the script needs a specific font.
4. Add the language instruction used by `language_name()` so Gemini answers in that language.

Keep translation keys stable and use `{placeholder}` fields where translated messages need values.
=======
# EduSolve-AI-Student-Learning-Assistant
An AI-powered student learning platform built with Python and Streamlit, featuring a Gemini-powered AI tutor, subject-focused learning, PDF-based question answering using RAG and ChromaDB, multilingual support, conversation history, and an interactive drone light show intro.
>>>>>>> 310395fe4c7c9b0b367132d46227ea32c5998145
