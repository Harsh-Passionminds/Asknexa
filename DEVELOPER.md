# AskNexa Developer Guide

This document helps developers customize, extend, and deploy **AskNexa** (v1.0.0). It covers the codebase structure, UI customization, backend customization, local development, and installation workflows.

---

## Table of Contents

1. [Project Structure](#project-structure)
2. [Installation for Developers](#installation-for-developers)
3. [Customizing the UI](#customizing-the-ui)
4. [Customizing the Backend](#customizing-the-backend)
5. [API Overview](#api-overview)
6. [RAG Pipeline](#rag-pipeline)
7. [Adding Features](#adding-features)
8. [Deployment Checklist](#deployment-checklist)
9. [Troubleshooting for Developers](#troubleshooting-for-developers)

---

## Project Structure

```
AskNexa/
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI entry, UI static file serving
│   │   ├── config.py               # Settings, paths, model defaults
│   │   ├── database.py             # SQLite + SQLAlchemy setup
│   │   ├── api/
│   │   │   ├── auth.py             # Login, password change
│   │   │   ├── chat.py             # Chat, sessions, marketing
│   │   │   ├── documents.py        # Upload, list, delete
│   │   │   ├── admin.py            # Users, models, health
│   │   │   └── progress.py         # SSE + polling progress
│   │   ├── core/
│   │   │   ├── auth.py             # JWT, bcrypt, role checks
│   │   │   └── progress.py         # In-memory progress tracker
│   │   ├── models/orm.py           # User, ChatSession, Document, etc.
│   │   ├── schemas/__init__.py     # Pydantic request/response models
│   │   └── services/
│   │       ├── bootstrap.py        # Admin user seeding
│   │       ├── chunker.py          # Text chunking for RAG
│   │       ├── document_processor.py  # PDF, DOCX, TXT, XLSX, CSV extraction
│   │       ├── embeddings.py       # sentence-transformers wrapper
│   │       ├── ingestion.py        # Upload → chunk → embed → index
│   │       ├── llm.py              # Ollama API client
│   │       ├── marketing_templates.py  # Marketing prompt templates
│   │       ├── rag_service.py      # RAG chat generation
│   │       └── vector_store.py     # ChromaDB operations
│   ├── static/                     # ★ Production UI (no build step)
│   │   ├── index.html
│   │   ├── app.js
│   │   └── style.css
│   └── requirements.txt
├── frontend/                       # Optional React UI (requires npm build)
│   ├── src/
│   │   ├── App.jsx
│   │   ├── api.js
│   │   └── components/
│   └── package.json
├── scripts/
│   ├── download_bundle.sh          # Dev machine: full offline bundle
│   ├── download_bundle_docker.sh   # Dev machine: Linux wheels via Docker
│   ├── download_bundle_linux.sh    # Target/Linux: download packages with internet
│   ├── install.sh                  # Target: offline install + systemd
│   └── start_dev.sh                # Local dev server
├── models/embeddings/              # Offline embedding model files
├── bundle/offline-packages/        # Offline Python wheels
├── data/                           # Runtime: DB, uploads, ChromaDB (gitignored)
├── README.md
├── CHANGELOG.md
└── DEVELOPER.md                    # This file
```

---

## Installation for Developers

### Local development (with internet)

```bash
cd AskNexa
python3 -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt

# Ollama + LLM model
ollama pull llama3.2:3b

# Embedding model (one-time)
python3 -c "
from sentence_transformers import SentenceTransformer
SentenceTransformer('all-MiniLM-L6-v2').save('models/embeddings/all-MiniLM-L6-v2')
"

# Start backend (serves backend/static UI at http://localhost:8080)
bash scripts/start_dev.sh
```

Optional React frontend (separate terminal):

```bash
cd frontend
npm install
npm run dev   # http://localhost:5173 — proxies /api to :8080
```

### Target server — internet available (recommended)

```bash
# On target Linux server
cd /opt/AskNexa
sudo apt install -y python3 python3-pip python3.12-venv   # match your Python version

chmod +x scripts/*.sh
bash scripts/download_bundle_linux.sh   # downloads wheels into bundle/
bash scripts/install.sh                 # creates venv, installs, sets up systemd
sudo systemctl start asknexa
```

### Target server — fully offline

**On dev machine:**

```bash
export ASKNEXA_TARGET_PYTHON=3.12   # must match target: python3 --version

# macOS — use Docker for Linux wheels
bash scripts/download_bundle_docker.sh
bash scripts/download_bundle.sh --skip-packages

# Linux dev machine
bash scripts/download_bundle.sh
```

**Transfer and install:**

```bash
rsync -avz AskNexa/ user@target:/opt/AskNexa/

# On target
cd /opt/AskNexa
rm -rf venv                            # remove if copied from another OS
bash scripts/install.sh
sudo systemctl start asknexa
```

### After code changes — deploy to target

```bash
# Copy changed files (example)
scp -r backend/static backend/app user@target:/opt/AskNexa/backend/

sudo systemctl restart asknexa
# Hard-refresh browser: Ctrl+Shift+R
```

---

## Customizing the UI

AskNexa has **two UI options**. Choose based on your needs:

| UI | Location | Build required | Best for |
|----|----------|----------------|----------|
| **Bundled static** | `backend/static/` | No | Production, offline targets |
| **React** | `frontend/` | Yes (`npm run build`) | Richer UI, dev workflow |

**Serving priority** (in `backend/app/main.py`):
1. `frontend/dist/` — if React build exists
2. `backend/static/` — bundled fallback (default for production)
3. API-only JSON message — if neither exists

---

### Customizing `backend/static/` (recommended for production)

Files to edit:

| File | Purpose |
|------|---------|
| `backend/static/index.html` | Page structure, panels, forms |
| `backend/static/style.css` | Colors, layout, typography |
| `backend/static/app.js` | API calls, chat logic, upload handling |

#### Branding / colors

Edit CSS variables in `backend/static/style.css`:

```css
:root {
  --primary: #2563eb;    /* AskNexa primary brand color */
  --bg: #f8fafc;
  --surface: #fff;
  --text: #0f172a;
}
```

#### Add a new sidebar tab

1. Add a nav button in `index.html`:
   ```html
   <button data-panel="my-panel">My Panel</button>
   ```

2. Add a panel div:
   ```html
   <div id="panel-my-panel" class="panel">
     <div class="panel-scroll">...</div>
   </div>
   ```

3. Handle in `app.js` → `showPanel()` already loads panels by name.

#### API calls from static UI

All API calls go through the `api()` helper in `app.js`:

```javascript
const API = '/api';

async function api(path, opts = {}) {
  const headers = { Authorization: `Bearer ${token}`, ... };
  const res = await fetch(`${API}${path}`, { ...opts, headers });
  // ...
}

// Example: call a new endpoint
const data = await api('/my-endpoint', { method: 'POST', body: JSON.stringify({...}) });
```

Token is stored in `localStorage` as `asknexa_token`.

#### Upload progress

Use `trackProgress(operationId, 'element-id')` which polls `/api/progress/{id}/status`.

---

### Customizing `frontend/` (React)

```bash
cd frontend
npm install
npm run dev      # development
npm run build    # produces frontend/dist/ — takes priority over backend/static
```

Key files:

| File | Purpose |
|------|---------|
| `frontend/src/App.jsx` | Main layout, routing between panels |
| `frontend/src/api.js` | API client (mirror endpoints from `app.js`) |
| `frontend/src/components/` | Login, Chat, Documents, Admin, Marketing |
| `frontend/src/styles/index.css` | Global styles |
| `frontend/vite.config.js` | Dev proxy to backend `:8080` |

To add a React component:
1. Create `frontend/src/components/MyPanel.jsx`
2. Import and render in `App.jsx`
3. Add sidebar nav entry
4. Run `npm run build` and deploy `frontend/dist/` to target

---

## Customizing the Backend

### Configuration (`backend/app/config.py`)

```python
class Settings(BaseSettings):
    default_llm_model: str = "llama3.2:3b"
    available_llm_models: list[str] = ["llama3.2:3b", "phi3:mini", ...]
    chunk_size: int = 512          # RAG chunk size (characters)
    chunk_overlap: int = 64
    top_k_results: int = 8         # chunks retrieved per query
    embedding_model_path: Path = INSTALL_ROOT / "models/embeddings/all-MiniLM-L6-v2"
```

Override via environment variables with `ASKNEXA_` prefix:

```bash
ASKNEXA_DEFAULT_LLM_MODEL=phi3:mini
ASKNEXA_CHUNK_SIZE=1024
```

Or edit `.env` in the install root (created by `install.sh`).

---

### Adding a document format

Edit `backend/app/services/document_processor.py`:

```python
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".xlsx", ".csv", ".md"}  # add .md

@classmethod
def extract_text(cls, file_path: Path) -> str:
    if suffix == ".md":
        return cls._extract_txt(file_path)  # reuse text extractor
```

Update UI file input `accept` attribute in `index.html` and `frontend/`.

---

### Customizing RAG behavior

| File | What to change |
|------|----------------|
| `services/rag_service.py` | System prompts, context formatting, history handling |
| `services/vector_store.py` | ChromaDB collection, search, fallback logic |
| `services/chunker.py` | Chunk size strategy |
| `services/embeddings.py` | Embedding model loading |
| `config.py` | `top_k_results`, `chunk_size`, `chunk_overlap` |

**RAG system prompt** is in `rag_service.py` → `RAG_SYSTEM_PROMPT`. Edit to change how the LLM uses document context.

**Add metadata to chunks** in `vector_store.py` → `add_document_chunks()` metadatas dict.

---

### Adding marketing templates

Edit `backend/app/services/marketing_templates.py`:

```python
MARKETING_TEMPLATES["press_release"] = {
    "name": "Press Release",
    "description": "Generate a press release for AskNexa marketing",
    "system": "You are AskNexa, a PR writer...",
    "prompt_template": "Write a press release about: {topic}\n\nContext:\n{context}\n\n{additional_context}",
}
```

Templates are auto-exposed at `GET /api/chat/templates`.

---

### Adding API endpoints

1. Create or edit a router in `backend/app/api/`:
   ```python
   router = APIRouter(prefix="/myfeature", tags=["AskNexa MyFeature"])

   @router.get("/")
   async def list_items(current_user: User = Depends(get_current_user)):
       return {"items": []}
   ```

2. Register in `backend/app/main.py`:
   ```python
   from app.api import myfeature
   app.include_router(myfeature.router, prefix="/api")
   ```

3. Add Pydantic schemas in `backend/app/schemas/__init__.py` if needed.

4. For admin-only endpoints, use `Depends(get_current_admin)` from `app.core.auth`.

---

### Database models

ORM models are in `backend/app/models/orm.py`. After changes:

- Tables are auto-created on startup via `init_db()`
- For schema migrations in production, consider adding Alembic (not included in v1.0.0)

---

## API Overview

Base URL: `http://<host>:8080/api`

### Authentication

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/login/json` | Login `{username, password}` → JWT |
| GET | `/auth/me` | Current user (Bearer token) |
| POST | `/auth/change-password` | Change password |

### Chat

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/chat/sessions` | List chat sessions |
| GET | `/chat/sessions/{id}` | Session messages |
| POST | `/chat/send` | Send message `{message, session_id?, use_rag}` |
| DELETE | `/chat/sessions/{id}` | Delete session |
| GET | `/chat/templates` | Marketing templates |
| POST | `/chat/generate-marketing` | Generate marketing content |

### Documents

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/documents/` | List documents |
| POST | `/documents/upload` | Upload file (multipart) → `{operation_id}` |
| DELETE | `/documents/{id}` | Delete document |

### Admin (admin role required)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/admin/users` | List users |
| POST | `/admin/users` | Create user |
| DELETE | `/admin/users/{id}` | Deactivate user |
| GET | `/admin/models` | Get/set LLM model |
| PUT | `/admin/models` | Update active model |
| GET | `/admin/health` | System health + indexed chunk count |

### Progress

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/progress/{id}` | SSE stream |
| GET | `/progress/{id}/status` | Poll progress (used by static UI) |

Interactive API docs: `http://<host>:8080/docs` (when server is running).

---

## RAG Pipeline

```
Upload file
    ↓
document_processor.py  → extract text
    ↓
chunker.py             → split into overlapping chunks
    ↓
embeddings.py          → sentence-transformers encode
    ↓
vector_store.py        → ChromaDB index (data/chroma/)
    ↓
Chat query
    ↓
vector_store.search_similar()  → top-k chunks
    ↓
rag_service.py         → build prompt with DOCUMENT EXCERPTS
    ↓
llm.py                 → Ollama generate
    ↓
Response to user
```

**Data locations on target:**
- Uploads: `data/uploads/`
- Vector index: `data/chroma/`
- SQLite DB: `data/asknexa.db`

---

## Adding Features

### Example: add a "Summarize document" button

1. **Backend** — add endpoint in `api/documents.py`:
   ```python
   @router.post("/{document_id}/summarize")
   async def summarize_document(document_id: int, ...):
       # fetch chunks from ChromaDB, call ollama_service.generate()
   ```

2. **UI** — add button in `backend/static/app.js` → `loadDocuments()`:
   ```javascript
   <button onclick="summarizeDoc(${d.id})">Summarize</button>
   ```

3. Deploy changed files and `sudo systemctl restart asknexa`.

---

## Deployment Checklist

- [ ] `python3 --version` on target matches `ASKNEXA_TARGET_PYTHON` used for bundle
- [ ] `python3.X-venv` installed on target
- [ ] `bundle/offline-packages/` contains Linux wheels (not macOS)
- [ ] `models/embeddings/all-MiniLM-L6-v2/` present
- [ ] Ollama installed with at least one model (`llama3.2:3b`)
- [ ] `backend/static/` present (or `frontend/dist/` if using React build)
- [ ] `bash scripts/install.sh` completed without errors
- [ ] `sudo systemctl status asknexa` shows active
- [ ] `curl http://localhost:8080/api/health` returns OK
- [ ] Browser shows login page at `http://<ip>:8080`
- [ ] Admin login works; password change enforced
- [ ] Document upload shows success message
- [ ] Chat with RAG returns answers from uploaded documents
- [ ] Admin health shows `indexed_chunks > 0` after upload

---

## Troubleshooting for Developers

### UI not loading (404 JSON)

- Ensure `backend/static/index.html` exists on target
- Check `main.py` → `_resolve_static_dir()` path logic
- Restart service after copying static files

### RAG not using documents

- Check Admin → indexed chunks > 0
- Start a **new chat** (old sessions may have bad context)
- Verify "Use uploaded documents (RAG)" is checked
- Inspect `rag_service.py` prompt in logs (add temporary `print(prompt)`)
- Re-upload document to re-index with current embedding model

### ChromaDB metadata errors

- Metadata values must be strings, ints, floats, or bools (ChromaDB requirement)
- `vector_store.py` stores `document_id` as string

### Progress not updating in UI

- Static UI uses polling: `GET /api/progress/{id}/status`
- Ensure `progress.py` status endpoint is deployed
- Background upload task uses separate DB session in `documents.py`

### venv issues on Debian/Ubuntu

- Never use system `pip` directly — always use `venv/bin/pip`
- `rm -rf venv` and re-run `install.sh` if venv was copied from macOS
- Install `python3.X-venv` package

---

## Version

This guide applies to **AskNexa v1.0.0** (initial release).

See [CHANGELOG.md](CHANGELOG.md) for release history and [README.md](README.md) for user-facing installation instructions.
