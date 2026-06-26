# AskNexa Developer Guide

This document helps developers customize, extend, and deploy **AskNexa** (v1.1.0). It covers the codebase structure, UI customization, backend customization, local development, and installation workflows.

---

## Table of Contents

1. [Project Structure](#project-structure)
2. [User Isolation](#user-isolation)
3. [Installation for Developers](#installation-for-developers)
4. [Frontend development on Windows](#frontend-development-on-windows)
5. [Customizing the UI](#customizing-the-ui)
6. [Customizing the Backend](#customizing-the-backend)
7. [API Overview](#api-overview)
8. [RAG Pipeline](#rag-pipeline)
9. [Adding Features](#adding-features)
10. [Deployment Checklist](#deployment-checklist)
11. [Troubleshooting for Developers](#troubleshooting-for-developers)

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
│   │   │   ├── auth.py             # JWT (with uid), bcrypt, role checks
│   │   │   ├── documents.py        # Per-user document ownership helpers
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

## User Isolation

AskNexa enforces **complete per-user data isolation**. When adding features, always scope data to `current_user.id`.

### What is isolated

| Resource | Backend enforcement | Storage |
|----------|---------------------|---------|
| Chat sessions | `ChatSession.user_id == current_user.id` | SQLite |
| Documents (list/delete) | `Document.uploaded_by == current_user.id` | SQLite |
| File uploads | `save_upload_file(..., user_id)` | `data/uploads/user_{id}/` |
| Vector index | `user_id` in ChromaDB metadata + `where` filter | `data/chroma/` |
| RAG chat | `search_similar(query, user_id)` | ChromaDB |
| Marketing RAG | `build_rag_context(topic, user_id)` | ChromaDB |

### Key files

```python
# List only current user's documents
from app.core.documents import list_user_documents, get_owned_document

docs = await list_user_documents(db, current_user.id)
doc = await get_owned_document(db, document_id, current_user)  # 403 if not owner

# RAG search scoped to user
chunks = search_similar(query, user_id=current_user.id)

# JWT includes user id (uid) — issued on login
create_access_token(data={"sub": user.username, "uid": user.id, "role": user.role.value})
```

### UI expectations

- Clear chat sessions and document list on **logout** and **login**
- Use `cache: 'no-store'` on API fetches
- Filter documents client-side: `docs.filter(d => d.uploaded_by === user.id)`
- React: remount `DocumentManager` with `key={user?.id}` on user change

### Adding new features

Any new user-owned resource must:
1. Store `user_id` / `uploaded_by` foreign key in the database
2. Filter all list/get/delete queries by `current_user.id`
3. Tag ChromaDB metadata with `user_id` if indexed for RAG
4. Clear UI state on logout/login

---

## Installation for Developers

### Default admin credentials

On a **fresh install** (empty database), AskNexa creates one bootstrap admin account:

| Field | Default value |
|-------|----------------|
| Username | `admin` |
| Password | `AskNexa@Admin123` |

**First login:** you are required to change this password before using the app.

**Notes:**

- Credentials are defined in `backend/app/config.py` (`default_admin_username`, `default_admin_password`) and seeded by `backend/app/services/bootstrap.py` only when **no users exist** in the database.
- Override before first start with environment variables (or `.env` in the install root):
  - `ASKNEXA_DEFAULT_ADMIN_USERNAME`
  - `ASKNEXA_DEFAULT_ADMIN_PASSWORD`
- If the database already has users, changing env vars does **not** reset the admin password — use **Settings → Change Password** or another admin account.
- Each isolated instance (e.g. `/opt/AskNexa` and `/opt/AskNexa-dev2`) has its **own** database and admin account.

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

See [Frontend development on Windows](#frontend-development-on-windows) for a Windows-only UI workflow when AskNexa is already running on the target.

---

## Frontend development on Windows

Use this workflow when:

- AskNexa is **already installed and running** on the target Linux server
- The developer works on a **Windows machine**
- Changes are **frontend only** (no bundle rebuild, no backend redeploy)

Replace `/opt/AskNexa` and `TARGET_IP` with your install path and server address.

### Step 0 — Confirm which UI the target serves

SSH into the target and check which directory is active (see [serving priority](#customizing-the-ui)):

```bash
cd /opt/AskNexa

# If this exists, the server uses the React build (not backend/static)
ls frontend/dist/index.html

# Bundled static UI (typical for offline production installs)
ls backend/static/index.html
```

| Active on target | Edit on Windows | Copy to target |
|------------------|-----------------|----------------|
| `backend/static/` only | `backend/static/*` | `/opt/AskNexa/backend/static/` |
| `frontend/dist/` exists | `frontend/src/*` → build | `/opt/AskNexa/frontend/dist/` |

If you copy to `backend/static/` but the server is serving `frontend/dist/`, your changes will not appear.

### Path A — Static UI (no Node.js on Windows)

Best when the target uses `backend/static/` (default for bundled offline installs).

**1. Get the code on Windows**

```powershell
git clone <repo-url> AskNexa
cd AskNexa
```

Or work with only these files:

```
backend/static/index.html
backend/static/app.js
backend/static/style.css
```

**2. Edit locally**

Change files under `backend/static/`. API calls use `/api/...` relative to the server — no URL changes needed when accessing `http://TARGET_IP:8080`.

**3. Copy changed files to the target**

Using **scp** (Windows OpenSSH):

```powershell
scp backend/static/index.html user@TARGET_IP:/opt/AskNexa/backend/static/
scp backend/static/app.js      user@TARGET_IP:/opt/AskNexa/backend/static/
scp backend/static/style.css   user@TARGET_IP:/opt/AskNexa/backend/static/
```

Or use **WinSCP** / **FileZilla**:

- Local folder: `AskNexa\backend\static\`
- Remote folder: `/opt/AskNexa/backend/static/`

**4. Restart the service on the target**

```bash
sudo systemctl restart asknexa
sudo systemctl status asknexa
```

A restart is recommended after each deploy. Static files are read from disk, but restarting confirms the service is healthy.

**5. Verify in the browser**

- Open `http://TARGET_IP:8080`
- Hard refresh: **Ctrl+Shift+R**
- Confirm your UI change is visible

### Path B — React UI (Node.js required on Windows)

Use only if the target serves `frontend/dist/` (or you intentionally deploy a React build).

**1. Install Node.js 18+** from [nodejs.org](https://nodejs.org).

**2. Edit and build on Windows**

```powershell
cd AskNexa\frontend
npm install
# edit files under frontend\src\
npm run build
```

Build output: `frontend\dist\`

**3. Copy `dist` to the target**

```powershell
scp -r frontend/dist/* user@TARGET_IP:/opt/AskNexa/frontend/dist/
```

Or upload the `dist` folder with WinSCP.

**4. Restart and verify**

```bash
sudo systemctl restart asknexa
```

Hard refresh the browser (**Ctrl+Shift+R**).

### Quick reference (Windows → running target)

| Step | Action |
|------|--------|
| 1 | Confirm active UI on target (`frontend/dist` vs `backend/static`) |
| 2 | Edit the matching files on Windows |
| 3 | React only: `npm run build` |
| 4 | Copy files to the same path on the target |
| 5 | `sudo systemctl restart asknexa` |
| 6 | Hard refresh browser (**Ctrl+Shift+R**) |

### Notes

- **No full install needed** — backend, models, and `venv` stay on the server; only UI files change.
- **Backend API changes** require copying `backend/app/` and restarting — this workflow is UI-only.
- **Browser cache** — always hard refresh after deploy.
- **Git alternative** — if the target can `git pull`, commit on Windows and pull on the server instead of `scp`.

### Minimal example (one static file change)

```powershell
# Windows — edit backend/static/app.js, then:
scp backend/static/app.js user@192.168.1.50:/opt/AskNexa/backend/static/
```

```bash
# Target
sudo systemctl restart asknexa
```

Open `http://192.168.1.50:8080` and press **Ctrl+Shift+R**.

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
    chunk_size: int = 512          # Legacy fallback chunk size (characters)
    chunk_overlap: int = 64
    section_chunk_size: int = 1000 # Section-aware chunk size
    section_chunk_overlap: int = 128
    top_k_results: int = 8         # chunks retrieved per Q&A query
    synthesis_chunks_per_section: int = 8
    synthesis_max_sections: int = 24
    rag_fact_temperature: float = 0.15
    rag_compose_temperature: float = 0.25
    rag_enhancement_temperature: float = 0.65
    rag_qa_temperature: float = 0.2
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
| `services/rag_service.py` | Routes Q&A vs synthesis; grounded Q&A prompts |
| `services/synthesis.py` | Map → harvest → compose → verify pipeline |
| `services/retrieval.py` | Synthesis detection, per-section retrieval |
| `services/structured_document.py` | DOCX/PDF section extraction |
| `services/section_chunker.py` | Section-first chunking + TOC JSON |
| `services/vector_store.py` | ChromaDB collection, hybrid search, section filters |
| `services/chunker.py` | Legacy chunk size strategy (fallback) |
| `services/embeddings.py` | Embedding model loading |
| `config.py` | `top_k_results`, `section_chunk_size`, `synthesis_chunks_per_section`, temperatures |

**Synthesis mode** triggers on requests containing keywords like *presentation*, *brochure*, *website*, *slides*. See `retrieval.py` → `SYNTHESIS_KEYWORDS`.

**Document outline** is stored in `documents.section_index` (JSON). Re-upload documents after upgrading to populate section metadata.

**Add metadata to chunks** in `vector_store.py` → `add_document_chunks()`.

See also: [docs/OUTPUT-ENHANCEMENT-PROPOSAL.md](../docs/OUTPUT-ENHANCEMENT-PROPOSAL.md), [docs/RAG-CONTENT-GENERATION-ANALYSIS.md](../docs/RAG-CONTENT-GENERATION-ANALYSIS.md).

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
| POST | `/auth/change-password` | Change own password |
| GET | `/auth/password-requirements` | Password strength rules for the UI |
| POST | `/admin/users/{id}/reset-password` | Admin reset another user's password `{new_password}` |

### Chat

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/chat/sessions` | List chat sessions |
| GET | `/chat/sessions/{id}` | Session messages |
| POST | `/chat/send` | Send message `{message, session_id?, use_rag}` |
| DELETE | `/chat/sessions/{id}` | Delete session |
| GET | `/chat/templates` | Marketing templates |
| POST | `/chat/generate-marketing` | Generate marketing content |

### Documents (current user only)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/documents/` | List documents uploaded by current user |
| POST | `/documents/upload` | Upload file (multipart) → `{operation_id}` |
| DELETE | `/documents/{id}` | Delete own document (403 if not owner) |

`DocumentResponse` includes `uploaded_by` (user id).

### Admin (admin role required)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/admin/users` | List users |
| POST | `/admin/users` | Create user |
| DELETE | `/admin/users/{id}` | Deactivate user |
| GET | `/admin/models` | Get/set LLM model |
| PUT | `/admin/models` | Update active model |
| GET | `/admin/health` | System health + indexed chunks (current admin user only) |

### Text to Audio (all authenticated users)

Standalone speech synthesis — not tied to chat sessions.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/tts/config` | Limits and defaults (`max_chars`, speed range, `engine_ready`) |
| GET | `/tts/voices` | Available Piper voices (US/GB, male/female) |
| POST | `/tts/synthesize` | `{text, voice_id, speed}` → `{job_id, operation_id, download_url}` |
| GET | `/tts/{job_id}/download` | Download generated WAV (current user only) |

Voice IDs: `en_us_male`, `en_us_female`, `en_gb_male`, `en_gb_female`.

Poll `/progress/{operation_id}/status` while synthesis runs. Audio files are stored under `data/tts/user_{id}/{job_id}/` and expire after 24 hours (configurable via `ASKNEXA_TTS_JOB_TTL_HOURS`).

Offline assets (bundle): `models/piper/piper` binary + ONNX models in `models/tts/`.

### Progress

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/progress/{id}` | SSE stream |
| GET | `/progress/{id}/status` | Poll progress (used by static UI) |

Interactive API docs: `http://<host>:8080/docs` (when server is running).

---

## RAG Pipeline

```
Upload file (per user)
    ↓
ingestion.py           → save to data/uploads/user_{id}/
    ↓
document_processor.py  → extract text
    ↓
chunker.py             → split into overlapping chunks
    ↓
embeddings.py          → sentence-transformers encode
    ↓
vector_store.py        → ChromaDB index with user_id metadata
    ↓
Chat query (same user)
    ↓
vector_store.search_similar(query, user_id)  → top-k chunks (user-scoped)
    ↓
rag_service.py         → build prompt with DOCUMENT EXCERPTS
    ↓
llm.py                 → Ollama generate
    ↓
Response to user
```

**Data locations on target:**
- Uploads: `data/uploads/user_{id}/` (per user)
- Vector index: `data/chroma/` (shared store, filtered by `user_id` metadata)
- SQLite DB: `data/asknexa.db`

---

## Adding Features

### Example: add a "Summarize document" button

1. **Backend** — add endpoint in `api/documents.py` using ownership helper:
   ```python
   @router.post("/{document_id}/summarize")
   async def summarize_document(document_id: int, current_user: User = Depends(get_current_user), db: ...):
       doc = await get_owned_document(db, document_id, current_user)
       # fetch user-scoped chunks: search_similar(..., user_id=current_user.id)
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
- [ ] User A cannot see User B's documents or chat sessions
- [ ] Logout/login clears previous user's UI state
- [ ] Admin health shows `indexed_chunks > 0` after that admin uploads a document

---

## Troubleshooting for Developers

### Chat fails with `[Errno -2] Name or service not known` (HTTP 500)

Document upload can succeed while chat fails — upload uses **local embeddings + ChromaDB**; chat also calls **Ollama** for the LLM reply.

**Fix:**

1. Check Ollama URL in the instance `.env`:
   ```bash
   grep OLLAMA /opt/AskNexa-dev2/.env
   ```
   Must be exactly:
   ```
   ASKNEXA_OLLAMA_BASE_URL=http://127.0.0.1:11434
   ```
   Common mistakes: typo (`127.0..0.1`), hostname that does not resolve (`ollama` with no DNS), trailing spaces, missing `http://`.

2. Verify Ollama is running and reachable:
   ```bash
   systemctl status ollama
   curl http://127.0.0.1:11434/api/tags
   ```

3. If Ollama is down, start it and ensure a model is installed:
   ```bash
   sudo systemctl start ollama
   ollama list
   ollama pull llama3.2:3b   # if missing
   ```

4. Restart AskNexa after `.env` changes:
   ```bash
   sudo systemctl restart asknexa-dev2
   ```

5. In the UI (admin): **Settings → Admin** health should show `Ollama: OK`.

**Other log lines (usually not the chat failure):**

- `Failed to send telemetry event` — ChromaDB/posthog noise; safe to ignore.
- `model was created with version 5.1.2, however, your version is 3.3.1` — sentence-transformers version mismatch warning; re-download embedding model on target if search quality is poor.

### UI not loading (404 JSON)

- Ensure `backend/static/index.html` exists on target
- Check `main.py` → `_resolve_static_dir()` path logic
- Restart service after copying static files

### Users see each other's documents or chats

- Ensure v1.0.1+ is deployed (`grep list_user_documents backend/app/api/documents.py`)
- Users must **logout and login** after upgrade (new JWT with `uid`)
- Hard-refresh browser (`Ctrl+Shift+R`)
- Verify `backend/static/app.js` clears document list on login/logout
- Re-upload documents after upgrade (old ChromaDB chunks may lack `user_id`)

### RAG not using documents

- Check Admin → indexed chunks > 0
- Start a **new chat** (old sessions may have bad context)
- Verify "Use uploaded documents (RAG)" is checked
- Inspect `rag_service.py` prompt in logs (add temporary `print(prompt)`)
- Re-upload document to re-index with current embedding model

### ChromaDB metadata

- Metadata values must be strings, ints, floats, or bools (ChromaDB requirement)
- `vector_store.py` stores `document_id` and `user_id` as strings
- All queries must include `where={"user_id": str(user_id)}`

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

This guide applies to **AskNexa v1.1.0**.

See [CHANGELOG.md](CHANGELOG.md) for release history and [README.md](README.md) for user-facing installation instructions.
