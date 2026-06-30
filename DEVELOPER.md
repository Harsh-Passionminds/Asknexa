# AskNexa Developer Guide

This document helps developers customize, extend, and deploy **AskNexa** (v1.2.0). It covers the codebase structure, UI customization, backend customization, local development, and installation workflows.

> **Conceptual overview (no code):** [How AskNexa Works](HOW-ASKNEXA-WORKS.md) — layman-friendly guide with diagrams for all features. Share with stakeholders, operators, and new team members.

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
10. [Presentation Builder](#presentation-builder)
11. [Deployment Checklist](#deployment-checklist)
12. [Second instance (dev2) on the same server](#second-instance-dev2-on-the-same-server)
13. [Troubleshooting for Developers](#troubleshooting-for-developers)
    - [Presentation narration audio missing](#presentation-slides-work-but-narration-audio-is-missing)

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
│   │   │   ├── admin.py            # Users, models, health, presentation settings
│   │   │   ├── tts.py              # Text to Audio API
│   │   │   ├── presentations.py    # Presentation Builder API
│   │   │   └── progress.py         # SSE + polling progress
│   │   ├── core/
│   │   │   ├── auth.py             # JWT (with uid), bcrypt, role checks
│   │   │   ├── documents.py        # Per-user document ownership helpers
│   │   │   ├── presentations.py    # Presentation job paths and metadata
│   │   │   ├── tts.py              # Piper voice definitions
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
│   │       ├── presentation_service.py # PPTX generation + optional narration
│   │       ├── presentation_template.py # Template validation, black theme, audio embed
│   │       ├── presentation_progress.py # Layman-friendly progress messages
│   │       ├── tts_service.py      # Piper synthesis jobs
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
├── data/                           # Runtime: DB, uploads, ChromaDB, presentations (gitignored)
├── README.md
├── CHANGELOG.md
├── DEVELOPER.md                    # This file
└── docs/
    ├── HOW-ASKNEXA-WORKS.md        # Layman-friendly feature guide (diagrams)
    ├── PRESENTATION-PROJECTS.md    # Export/import project file format
    ├── AskNexa-Client-Demo.pptx
    ├── OUTPUT-ENHANCEMENT-PROPOSAL.md
    └── RAG-CONTENT-GENERATION-ANALYSIS.md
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

**Optional — image text (OCR) at document ingest** (DOCX/PDF embedded images):

```bash
# macOS
brew install tesseract

# Debian/Ubuntu
sudo apt install -y tesseract-ocr tesseract-ocr-eng

# Verify
tesseract --version
```

Python deps (`pytesseract`, `Pillow`) are in `backend/requirements.txt`. OCR runs at **upload/re-index** time only (not during chat). Admin **Settings → Health** shows OCR status. Re-index existing documents after enabling OCR.

Environment overrides (optional): `ASKNEXA_OCR_ENABLED`, `ASKNEXA_OCR_LANGUAGES` (default `eng`), `ASKNEXA_OCR_TESSERACT_CMD` (non-standard binary path).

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
sudo apt install -y tesseract-ocr tesseract-ocr-eng       # optional: image text in DOCX/PDF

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
| GET | `/admin/presentation-settings` | Max slides per presentation |
| PUT | `/admin/presentation-settings` | Update `{max_slides}` (1–200) |
| GET | `/admin/health` | System health + indexed chunks (current admin user only) |

### Presentation Builder (all authenticated users)

Standalone `.pptx` generation — not tied to chat or RAG. Uses **python-pptx** for slide assembly and **Piper TTS** (optional) for per-slide narration.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/presentations/config` | Limits, TTS readiness, narration unavailable reason |
| POST | `/presentations/templates/upload` | Upload `.pptx` template (multipart) → validates layout |
| POST | `/presentations/generate` | Build deck → `{job_id, operation_id, download_url}`; body includes optional `output_filename` |
| GET | `/presentations/templates/{template_id}/download` | Download ephemeral template (for project export embedding) |
| GET | `/presentations/{job_id}/download` | Download generated `.pptx` (uses sanitized filename from job meta) |

**Generate request body:**

```json
{
  "template_id": "optional-uuid-from-upload",
  "voice_id": "en_us_female",
  "speed": 1.0,
  "slides": [
    {
      "title": "Slide title",
      "body": "Bullet one\nBullet two",
      "narrator_text": "Optional spoken narration for this slide"
    }
  ]
}
```

- Omit `template_id` to use the **black slide theme** (white title/body on black background).
- Omit `narrator_text` (or leave empty) for slides without audio.
- Poll `/progress/{operation_id}/status` during generation (layman-friendly step messages).

**Template requirements:**

- File format: `.pptx` only
- Slide master must include a layout with **Title** and **Content** placeholders
- Branding (logo, colors) should live on the **slide master**, not only on a sample slide
- Max file size: configurable (default 25 MB)

**Key backend files:**

| File | Role |
|------|------|
| `api/presentations.py` | REST routes |
| `services/presentation_service.py` | Validation, TTS per slide, job orchestration |
| `services/presentation_template.py` | Template validation, text styling, audio embed |
| `core/presentations.py` | Job paths under `data/presentations/user_{id}/` |

**Data locations:**

```text
data/presentations/user_{id}/
├── templates/{template_id}.pptx    # uploaded templates (per session)
└── jobs/{job_id}/
    ├── meta.json                   # slide_count, slides_with_narration, audio_files
    ├── presentation.pptx           # output
    └── slide_001.wav               # per-slide TTS (debugging; TTL cleanup)
```

**Viewer compatibility:**

| Viewer | Embedded narration |
|--------|-------------------|
| Microsoft PowerPoint (desktop) | Supported — speaker icon bottom-right; click to play in Slide Show |
| Google Drive / Google Slides | Not supported — conversion drops or hides embedded audio |
| LibreOffice Impress | Limited |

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
ingestion.py              → save to data/uploads/user_{id}/
    ↓
structured_document.py    → extract paragraphs/headings (DOCX, PDF, etc.)
    ↓
ocr_enrichment.py         → optional Tesseract OCR on embedded images (DOCX/PDF)
    ↓
section_chunker.py        → section-aware chunks + section_index JSON (incl. OCR stats)
    ↓
embeddings.py             → sentence-transformers encode
    ↓
vector_store.py           → ChromaDB index with user_id metadata
    ↓
Chat query (same user)
    ↓
vector_store.search_similar(query, user_id)  → top-k chunks (user-scoped)
    ↓
rag_service.py            → build prompt with DOCUMENT EXCERPTS
    ↓
llm.py                    → Ollama generate
    ↓
Response to user
```

**OCR notes:** Images are only indexed when Tesseract confidence gates pass (see `backend/app/services/ocr_service.py`). Low-quality, tiny, or duplicate image text is skipped. OCR blocks are tagged `source=image_ocr` in structured extraction and appear in chunks as `[Text from image — …]`.

**Data locations on target:**
- Uploads: `data/uploads/user_{id}/` (per user)
- Vector index: `data/chroma/` (shared store, filtered by `user_id` metadata)
- SQLite DB: `data/asknexa.db`
- Presentations: `data/presentations/user_{id}/` (templates + job output)
- TTS jobs: `data/tts/user_{id}/`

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

## Presentation Builder

### Overview

The Presentation Builder lets users create `.pptx` files offline with:

1. Optional **custom template** (uploaded `.pptx`) or default **black theme**
2. Per-slide **title** and **body** text (app-managed font sizes; one bullet per line in body)
3. Optional **narrator text** per slide → Piper TTS → WAV embedded on the slide

It reuses the Text to Audio Piper stack but does **not** use Ollama or RAG.

### UI flow (`backend/static/`)

| Panel | IDs / behaviour |
|-------|-----------------|
| Sidebar | `data-panel="presentations"` → `#panel-presentations` |
| Project | `#pres-project-name`, `#pres-output-filename`, Export / Import / New project |
| Template | `#pres-template-input` → `POST /presentations/templates/upload` |
| Slide form | Title, body, optional narrator → **Add slide** |
| Slide list | Reorder ↑↓, edit, delete; shows **With narration** / **No narration** |
| Generate | `POST /presentations/generate` with `output_filename` → progress poll → download |

**Projects:** Stored on the **user's machine** as `.asknexa-project.json` (export/import in browser). Not persisted in SQLite. See [docs/PRESENTATION-PROJECTS.md](docs/PRESENTATION-PROJECTS.md).

Voice prefs stored in `localStorage` key `asknexa_pres_prefs`.

### Configuration (`config.py`)

| Setting | Default | Env override |
|---------|---------|--------------|
| `presentation_enabled` | `true` | `ASKNEXA_PRESENTATION_ENABLED` |
| `presentation_dir` | `data/presentations` | — |
| `presentation_max_template_mb` | `25` | — |
| `presentation_default_max_slides` | `30` | `ASKNEXA_PRESENTATION_DEFAULT_MAX_SLIDES` |
| `presentation_max_title_chars` | `200` | — |
| `presentation_max_body_chars` | `4000` | — |
| `presentation_title_font_pt` | `32` | — |
| `presentation_body_font_pt` | `18` | — |
| `presentation_job_ttl_hours` | `24` | — |

Admin **max slides** is stored in SQLite `app_settings.max_presentation_slides` (overrides default for all users).

### Dependencies

- `python-pptx` in `backend/requirements.txt` — must be in offline wheel bundle after upgrade
- Piper binary: `models/piper/piper`
- At least one voice in `models/tts/` for narration

After adding `python-pptx`, on target:

```bash
cd /opt/AskNexa
bash scripts/download_bundle_linux.sh   # if online
bash scripts/install.sh
sudo systemctl restart asknexa
```

### Extending

- **New layout rules** — edit `presentation_template.py` → `find_title_content_layout()`
- **Audio position/size** — edit `embed_slide_audio()` (currently bottom-right, 1″ icon, top z-order)
- **Auto-play in Slide Show** — not implemented; would require OOXML animation elements (future work)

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
- [ ] **OCR (optional):** `tesseract --version` works; admin health shows **Image text (OCR): OK**
- [ ] Re-index DOCX/PDF with text-in-images after enabling OCR; progress shows image OCR step
- [ ] `python-pptx` installed in venv (`venv/bin/python -c "import pptx"`)
- [ ] **Presentations** panel loads; generate without template produces black-theme `.pptx`
- [ ] Narration: Piper OK in admin health; slide with narrator text plays in **PowerPoint desktop**
- [ ] Admin can set max slides per presentation in Settings

---

## Second instance (dev2) on the same server

Use a **separate install directory**, **port**, **systemd unit name**, and **`.env`** so dev2 does not share data with production.

| Item | Production example | Dev2 example |
|------|-------------------|--------------|
| Install dir | `/opt/AskNexa` | `/opt/AskNexa-dev2` |
| Port | `8080` | `8081` |
| systemd unit | `asknexa.service` | `asknexa-dev2.service` |
| Database | `data/asknexa.db` (under install dir) | separate file in dev2 dir |
| `.env` | own `ASKNEXA_SECRET_KEY` | own secret key |

**Install dev2 (on the server, from the dev2 directory):**

```bash
cd /opt/AskNexa-dev2
sudo apt install -y python3 python3-venv python3-pip   # if not already installed

# Offline wheels must exist under bundle/offline-packages/
# (copy from prod or re-run download_bundle_linux.sh in this directory)

chmod +x scripts/*.sh
ASKNEXA_PORT=8081 ASKNEXA_SERVICE_NAME=asknexa-dev2 bash scripts/install.sh
sudo systemctl start asknexa-dev2
curl http://localhost:8081/api/health
```

**Share heavy assets (optional, saves disk):**

```bash
# From /opt/AskNexa-dev2 — only if models already exist in prod
ln -sfn /opt/AskNexa/models /opt/AskNexa-dev2/models
```

Do **not** symlink `data/` — each instance needs its own database and uploads.

**Manual systemd unit** (if you created the service by hand, it must match these paths exactly):

```ini
[Unit]
Description=AskNexa Dev2 - Offline RAG AI Chatbot
After=network.target ollama.service

[Service]
Type=simple
User=YOUR_LINUX_USERNAME
WorkingDirectory=/opt/AskNexa-dev2
Environment=ASKNEXA_DATA_DIR=/opt/AskNexa-dev2/data
Environment=PATH=/opt/AskNexa-dev2/venv/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=/opt/AskNexa-dev2/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8081 --app-dir /opt/AskNexa-dev2/backend
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Replace `YOUR_LINUX_USERNAME` with a real account on the server (`id -un`). Using a user that does not exist causes `status=217/USER`.

---

## Troubleshooting for Developers

### systemd `status=203/EXEC` — service will not start (activating auto-restart)

**Symptom:**

```text
Active: activating (auto-restart) (Result: exit-code)
Main PID: ... (code=exited, status=203/EXEC)
ExecStart=/opt/AskNexa-dev2/venv/bin/uvicorn ...
```

**Meaning:** systemd could not **execute** the `ExecStart` command. Almost always the **virtualenv or `uvicorn` binary is missing**, not executable, or points at a broken Python interpreter.

**Debug on the server (run in order):**

```bash
INSTALL=/opt/AskNexa-dev2   # change if your path differs

# 1) Does the uvicorn file exist?
ls -la "$INSTALL/venv/bin/uvicorn"

# 2) Is it executable?
test -x "$INSTALL/venv/bin/uvicorn" && echo "uvicorn: OK" || echo "uvicorn: MISSING or not executable"

# 3) Does the venv Python work?
"$INSTALL/venv/bin/python" --version
"$INSTALL/venv/bin/python" -c "import uvicorn, fastapi; print('imports OK')"

# 4) Wrong shebang? (common if venv was copied from another machine/path)
head -1 "$INSTALL/venv/bin/uvicorn"
# Should reference $INSTALL/venv/bin/python — not /opt/AskNexa/venv/... or a Mac path

# 5) Try starting exactly what systemd runs (as your service user)
sudo -u "$(grep ^User= /etc/systemd/system/asknexa-dev2.service | cut -d= -f2)" \
  "$INSTALL/venv/bin/uvicorn" app.main:app \
  --host 0.0.0.0 --port 8081 \
  --app-dir "$INSTALL/backend"
```

**Fix A — venv missing or never created (most common for dev2):**

```bash
cd /opt/AskNexa-dev2
rm -rf venv
python3 -m venv venv
venv/bin/pip install --upgrade pip
venv/bin/pip install --no-index --find-links=bundle/offline-packages \
  -r backend/requirements.txt
test -x venv/bin/uvicorn && echo "fixed" || echo "still broken"
sudo systemctl daemon-reload
sudo systemctl restart asknexa-dev2
sudo systemctl status asknexa-dev2
```

**Fix B — re-run install.sh with correct service name and port:**

```bash
cd /opt/AskNexa-dev2
ASKNEXA_PORT=8081 ASKNEXA_SERVICE_NAME=asknexa-dev2 bash scripts/install.sh
sudo systemctl restart asknexa-dev2
```

**Fix C — venv copied from another host or wrong Python version:**

Never copy `venv/` from macOS or another Linux box. Delete and recreate on the target (Fix A).

**Fix D — `User=` in unit file does not exist:**

```bash
grep ^User= /etc/systemd/system/asknexa-dev2.service
id dev2    # must succeed; use id -un for a real account
```

If status is `217/USER` instead of `203/EXEC`, this is the cause.

**Verify after fix:**

```bash
sudo systemctl status asknexa-dev2
curl http://localhost:8081/api/health
sudo journalctl -u asknexa-dev2 -n 30 --no-pager
```

Expected health response: `{"status":"ok","app":"AskNexa",...}`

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
- If `systemctl` shows **203/EXEC**, see [systemd status=203/EXEC](#systemd-status203exec--service-will-not-start-activating-auto-restart) above

### Presentation slides work but narration audio is missing

Narration uses **Piper TTS** (same as Text to Audio), then embeds a `.wav` on each slide via `python-pptx`. Slides can succeed while audio seems missing for several reasons — use the checks below in order.

#### 1) UI — was narrator text actually included?

- In **Slide order**, each card must show **“With narration”**, not “No narration”.
- Narrator text must be saved on the slide: fill the **Narrator text** field, then click **Add slide** (or **Save slide** when editing). Text left only in the form is **not** sent when you generate.
- During generation, progress should show:
  - `Creating narration for slide X of Y…`
  - `Adding sound to slide X of Y…`
- If you only see “Adding text to slide…”, no narrator text reached the server.

#### 2) Server — job folder (best place to debug)

Each build is stored under:

```text
<install-dir>/data/presentations/user_<USER_ID>/jobs/<JOB_ID>/
```

Examples for dev2:

```text
/opt/AskNexa-dev2/data/presentations/user_1/jobs/<job-id>/
├── meta.json
├── presentation.pptx
├── slide_001.wav          ← present if TTS ran for slide 1
├── slide_002.wav
└── ...
```

**Find the latest job** after generating:

```bash
INSTALL=/opt/AskNexa-dev2
ls -lt "$INSTALL/data/presentations/user_"*/jobs/*/meta.json 2>/dev/null | head -5

JOB_DIR="$INSTALL/data/presentations/user_1/jobs/<paste-job-id-here>"
cat "$JOB_DIR/meta.json"
ls -la "$JOB_DIR"
```

**Interpret `meta.json`:**

| Field | Meaning |
|-------|---------|
| `slides_with_narration` | How many slides had narrator text |
| `audio_files` | WAV files created (e.g. `slide_001.wav`) |
| `slide_count` | Total slides in the deck |

| What you see | Meaning |
|--------------|---------|
| `slides_with_narration: 0` | Narrator text never reached the server — fix UI / Add slide |
| `slides_with_narration > 0` but no `slide_*.wav` | Piper/TTS failed (check Text to Audio, Piper binary, `models/tts/`) |
| `slide_*.wav` exist and play with `aplay` / `ffplay` | TTS OK — issue is embed or PowerPoint playback |
| WAVs OK, see [pptx media check](#3-inspect-the-pptx-package) below | Audio is inside the file; see PowerPoint playback notes |

**Play a generated WAV on the server:**

```bash
file "$JOB_DIR/slide_001.wav"
aplay "$JOB_DIR/slide_001.wav"    # or: ffplay -nodisp -autoexit "$JOB_DIR/slide_001.wav"
```

#### 3) Inspect the `.pptx` package

A `.pptx` is a ZIP file. Embedded audio appears under `ppt/media/`:

```bash
unzip -l "$JOB_DIR/presentation.pptx" | grep -E 'ppt/media|\.wav'
```

You should see entries like `ppt/media/media1.wav`. If WAVs exist in the job folder but **not** inside the pptx, embedding failed (report with job id).

```bash
mkdir -p /tmp/pptx-check && unzip -q "$JOB_DIR/presentation.pptx" -d /tmp/pptx-check
ls -la /tmp/pptx-check/ppt/media/
```

#### 4) Text to Audio — isolate Piper

Open **Text to Audio**, paste the same narrator text, and generate. If that fails, presentation narration will fail too. Check **Settings → Admin** for `Text to Audio: OK`, Piper at `models/piper/piper`, and voice files in `models/tts/`.

#### 5) PowerPoint / viewer behaviour (audio embedded but “invisible”)

**Google Drive / Google Slides — not supported for playback**

If you open the `.pptx` from **Google Drive** (preview or “Open with Google Slides”), embedded PowerPoint audio is often **dropped or hidden** during conversion. The WAV files are still inside the original file (your `unzip -l` check proves that), but **Google will not show the speaker icon or play narration**.

**To hear narration:**

1. **Download** the `.pptx` from AskNexa (do not preview in Drive).
2. Open the downloaded file in **Microsoft PowerPoint** (desktop app — recommended).
3. In **Normal** view, look for a **speaker/media icon** at the **bottom-right** of each narrated slide.
4. **Slide Show → From Current Slide**, then **click the icon** to play (AskNexa does not auto-play audio).

**Microsoft PowerPoint desktop** is the supported viewer. LibreOffice Impress and Google Slides have limited or no support for embedded PPTX audio.

**Custom templates:** corporate masters may place large background images or footers over the bottom-right corner. AskNexa places the icon on the **top layer** at the bottom-right, sized ~1″, positioned from the template’s slide dimensions. If it is still hard to see, open in PowerPoint desktop (not Drive) and check that corner in Normal view.

- Optional: **Insert → Audio** on a test slide in PowerPoint to confirm your machine can play audio.

#### 6) Service logs during generation

```bash
sudo journalctl -u asknexa-dev2 -f
```

Generate a presentation while this runs. TTS/Piper errors may appear here if narration fails mid-job.

#### 7) Get `job_id` from the browser

In browser DevTools → **Network** → `POST /api/presentations/generate` → response body contains `job_id`. Use that to open the job folder above.

---

## Version

This guide applies to **AskNexa v1.3.0**.

See [CHANGELOG.md](CHANGELOG.md) for release history and [README.md](README.md) for user-facing installation instructions.
