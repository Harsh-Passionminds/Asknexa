# AskNexa

**AskNexa** is a fully offline RAG-based AI chatbot for document processing and marketing content generation. It runs on CPU-only Linux servers without a GPU, using local Ollama models and sentence-transformer embeddings.

**Version:** 1.2.0

## Features

- **Fully offline operation** — no internet required on the target server after installation
- **Multi-format document processing** — PDF, DOCX, TXT, XLSX, CSV
- **RAG-powered chat** — fast responses using pre-indexed document embeddings
- **Per-user isolation** — each user has their own documents, chat sessions, and RAG index scope
- **Reusable chat sessions** — browse and continue previous conversations (private per user)
- **Marketing content generation** — LinkedIn posts, brochures, flyers, website content, email campaigns
- **User management** — admin-controlled user accounts with role-based access (users cannot see each other's data)
- **Forced password change** — all new users must change password on first login
- **Progress tracking** — progress bars and success messages for upload and chat operations
- **Admin error visibility** — admins see detailed errors; regular users see success/failure only
- **Bundled static UI** — works without Node.js on the target server (`backend/static/`)
- **Text to Audio** — standalone offline speech synthesis (American/British English, male/female voices, downloadable WAV)
- **Image text (OCR)** — optional Tesseract extraction from embedded images in DOCX/PDF at upload time
- **Presentation Builder** — build `.pptx` slide decks with optional narration; **export/import projects** on your computer; custom output filename

## Architecture

```
AskNexa/
├── backend/
│   ├── app/              # FastAPI application
│   │   ├── api/          # REST API routes
│   │   ├── core/         # Auth, progress tracking, document ownership
│   │   ├── models/       # SQLAlchemy ORM
│   │   ├── schemas/      # Pydantic models
│   │   └── services/     # RAG, LLM, document processing
│   └── static/           # Bundled UI (no npm build required) ★ production default
├── frontend/             # Optional React + Vite UI (takes priority if built)
├── scripts/              # Installation and bundle scripts
├── models/               # Offline embedding models
├── bundle/               # Offline Python packages and Ollama models
└── data/                 # Runtime data (created on install)
```

### Technology Stack

| Component | Technology | Purpose |
|-----------|-----------|---------|
| Backend | FastAPI + Uvicorn | REST API server |
| UI (production) | `backend/static/` | Bundled HTML/CSS/JS — no build step |
| UI (optional) | React + Vite (`frontend/`) | Full-featured UI when `frontend/dist` exists |
| Database | SQLite | Users, sessions, documents |
| Vector Store | ChromaDB | Document embeddings for RAG |
| Embeddings | all-MiniLM-L6-v2 | CPU-friendly sentence embeddings |
| LLM | Ollama (llama3.2:3b) | Local CPU inference |
| Text-to-speech | Piper (ONNX) | Offline CPU speech synthesis |
| Presentations | python-pptx + Piper | Offline `.pptx` generation with optional embedded narration |
| Auth | JWT + bcrypt | User authentication |

### Recommended CPU Models (No GPU)

| Model | Size | Use Case |
|-------|------|----------|
| `llama3.2:3b` | ~2GB | Default — good balance of speed and quality |
| `phi3:mini` | ~2.3GB | Fast responses, good for chat |
| `qwen2.5:3b` | ~2GB | Strong multilingual support |
| `gemma2:2b` | ~1.6GB | Fastest, lighter workloads |

---

## Installation

AskNexa supports three deployment paths. Choose based on your environment.

### Prerequisites (all paths)

**On the target Linux server**, confirm Python version first — the bundle must match:

```bash
python3 --version
# Example: Python 3.12.3 → use ASKNEXA_TARGET_PYTHON=3.12 everywhere below
```

Install venv support (required on Debian/Ubuntu):

```bash
sudo apt update
sudo apt install -y python3 python3-pip python3.12-venv
# Replace 3.12 with your Python minor version

# Optional: extract text from images inside DOCX/PDF during indexing
sudo apt install -y tesseract-ocr tesseract-ocr-eng
```

---

### Path A — Target server has internet (recommended, simplest)

Copy the AskNexa source to the server, then download packages directly on Linux:

```bash
# 1. Copy project to target
rsync -avz AskNexa/ user@target-server:/opt/AskNexa/

# 2. On target server
cd /opt/AskNexa
chmod +x scripts/*.sh

# 3. Download Linux Python packages (uses venv — no system pip conflicts)
bash scripts/download_bundle_linux.sh

# 4. Download embedding model + Ollama models (if dev bundle script available)
#    Or ensure models/embeddings/all-MiniLM-L6-v2/ and Ollama models are present

# 5. Install AskNexa (run WITHOUT sudo for venv; script uses sudo only for systemd)
bash scripts/install.sh

# If you only need to refresh Python deps (e.g. after upgrade):
# source venv/bin/activate && pip install -r backend/requirements.txt

# 6. Start service
sudo systemctl start asknexa
sudo systemctl status asknexa
```

---

### Path B — Fully offline target (prepare bundle on dev machine)

**Phase 1: Dev machine with internet**

Requirements:
- Python 3.10 / 3.11 / 3.12
- Ollama (for LLM models)
- **Docker** (recommended on macOS for Linux-compatible wheels)
- Node.js + npm (optional — for React frontend build)

```bash
cd AskNexa
chmod +x scripts/*.sh

# Set Python version to match target server
export ASKNEXA_TARGET_PYTHON=3.12

# Step 1: Download Linux Python packages
# macOS — use Docker (recommended):
bash scripts/download_bundle_docker.sh

# Linux dev machine — direct download:
bash scripts/download_bundle.sh

# Step 2: Download embedding model, Ollama models, build frontend (skip packages if done above)
bash scripts/download_bundle.sh --skip-packages
```

**Phase 2: Transfer to target**

```bash
rsync -avz AskNexa/ user@target-server:/opt/AskNexa/
```

**Phase 3: Install on offline target**

```bash
cd /opt/AskNexa
chmod +x scripts/*.sh

# Remove broken venv if copied from another OS
rm -rf venv

bash scripts/install.sh
sudo systemctl start asknexa
```

---

### Path C — macOS dev machine → offline Linux (Docker required)

```bash
export ASKNEXA_TARGET_PYTHON=3.12

# Linux wheels via Docker
bash scripts/download_bundle_docker.sh

# Models, Ollama, optional frontend build
bash scripts/download_bundle.sh --skip-packages

# Copy entire folder to target, then install (Phase 3 above)
```

---

## Access AskNexa

| Item | Value |
|------|-------|
| URL | `http://<server-ip>:8080` |
| Default username | `admin` |
| Default password | `AskNexa@Admin123` |

Password change is **required** on first login.

### Verify installation

```bash
# API health
curl http://localhost:8080/api/health

# UI files present
ls /opt/AskNexa/backend/static/
# index.html  app.js  style.css

# Service logs
sudo journalctl -u asknexa -f
```

---

## Usage

### Document Upload

1. Open **Documents** in the sidebar
2. Upload PDF, DOCX, TXT, XLSX, or CSV
3. Wait for the progress bar and green **"indexed successfully"** message
4. Document list shows status and chunk count

### Text to Audio

1. Open **Text to Audio** in the sidebar (separate from chat)
2. Enter or paste text (up to 3,000 characters)
3. Choose **Accent** (American or British), **Voice** (male/female), and **Speed**
4. Click **Generate Audio** and wait for the progress bar
5. Preview in the browser or **Download WAV**

Voice preferences are saved in your browser. Requires Piper TTS assets from the offline bundle (`models/piper/` and `models/tts/`).

### Presentation Builder

Build PowerPoint presentations with slide text and optional narration. This feature is **independent of chat** and does not use RAG.

1. Open **Presentations** in the sidebar
2. Set **Project name** and **Output file name**
3. **Template (optional)** — upload a `.pptx` with **Title and Content** layout, or skip for black theme
4. **Narration voice (optional)** — accent, voice, speed (when narrator text is added)
5. Fill **Title**, **Slide text**, optional **Narrator text** → **Add slide** (repeat)
6. Reorder with **↑ / ↓** → **Generate Presentation** → download `.pptx`
7. **Export project** to save all inputs on your computer; **Import project** later to edit and regenerate

**Tips:**

- Narrator text must be saved on each slide (**Add slide** / **Save slide**) before you generate
- Slide list should show **"With narration"** for slides that include audio
- **Microsoft PowerPoint (desktop)** is the supported viewer for embedded narration
- **Google Drive / Google Slides** does not reliably show or play embedded PPTX audio — download the file and open in PowerPoint
- In PowerPoint, look for a **speaker icon** at the bottom-right of each narrated slide; click it in Slide Show to play (audio does not auto-play)

**Admin:** Settings → **Max slides per presentation** (default 30, range 1–200).

**Save your work:** Use **Export project** to download a `.asknexa-project.json` file to your computer (not stored on the server). **Import project** restores slides, voice settings, and template (if embedded). Set **Output file name** before generating (e.g. `Q3-Review.pptx`).

Requires `python-pptx` (installed with backend dependencies). Narration requires Piper TTS (`models/piper/` and `models/tts/`). See [Presentation Projects](docs/PRESENTATION-PROJECTS.md).

### Chat with Documents (RAG)

1. Click **+ New Chat** for a fresh session
2. Ensure **"Use uploaded documents (RAG)"** is checked above the text box
3. Ask questions about your uploaded documents
4. Previous sessions appear in the sidebar — click to resume

### Marketing Content

1. Open **Marketing** (React UI) or use the API `/api/chat/generate-marketing`
2. Select a template (LinkedIn, Brochure, Flyer, Website, Email)
3. Enter topic and optional instructions

### Admin Panel

Admin users can:
- Add and deactivate users
- Select the active LLM model
- Set **max slides per presentation** (Presentation Builder limit)
- View system health, Ollama status, TTS/Piper status, OCR status, and their own indexed chunk count
- See detailed error messages (regular users see generic messages only)

Admin users **cannot** see other users' documents, chat sessions, or RAG data.

### User Isolation

Each AskNexa user has a completely private workspace:

| Data | Isolation |
|------|-----------|
| Chat sessions | Only the owning user's sessions are listed and accessible |
| Uploaded documents | Listed, stored, and deleted per user (`data/uploads/user_{id}/`) |
| RAG search | ChromaDB queries filter by `user_id` — users only search their own documents |
| Marketing / chat RAG | Context built only from the logged-in user's indexed files |

After upgrading to v1.0.1+, users must **logout and login again** to receive a new JWT token.

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `{"detail":"Not Found"}` on `/` | Copy `backend/static/` to server; restart service |
| `externally-managed-environment` | Use `bash scripts/download_bundle_linux.sh` (uses venv, not system pip) |
| `sqlalchemy` missing from bundle | Rebuild bundle with `download_bundle_docker.sh`; match `ASKNEXA_TARGET_PYTHON` |
| `venv/bin/python: No such file` | `rm -rf venv` then re-run `bash scripts/install.sh` |
| Upload succeeds but no success message | Update `backend/static/app.js` (uses progress polling) |
| Chat says "can't access PDF" | Start **New Chat**; ensure RAG checkbox is on; re-upload document |
| See another user's documents | Upgrade to v1.0.1+; logout/login; hard-refresh browser |
| See another user's chats after login | Logout fully before switching users; start **New Chat** after login |
| Admin shows 0 indexed chunks | Re-upload document; check embedding model at `models/embeddings/all-MiniLM-L6-v2/` |
| Narration missing in presentation | Confirm slide list shows **With narration**; test **Text to Audio**; open `.pptx` in **PowerPoint desktop** (not Google Drive) |
| No speaker icon in Google Drive | Expected — download `.pptx` and open in Microsoft PowerPoint |
| `Narration is not available` | Install Piper + voice models (`models/piper/`, `models/tts/`); see DEVELOPER.md |
| Image text not in answers | Install `tesseract-ocr`; admin health **Image text (OCR)** must be OK; **re-index** the document |
| Presentation service won't start after upgrade | Re-run `bash scripts/install.sh` so `python-pptx` is installed in venv |

---

## Configuration

Environment variables (set in `.env` or systemd service):

| Variable | Default | Description |
|----------|---------|-------------|
| `ASKNEXA_SECRET_KEY` | auto-generated | JWT signing key |
| `ASKNEXA_DEFAULT_LLM_MODEL` | `llama3.2:3b` | Default Ollama model |
| `ASKNEXA_OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama API URL |
| `ASKNEXA_EMBEDDING_MODEL_PATH` | `models/embeddings/all-MiniLM-L6-v2` | Local embedding model |
| `ASKNEXA_TTS_ENABLED` | `true` | Enable Text to Audio and presentation narration |
| `ASKNEXA_OCR_ENABLED` | `true` | Enable image text extraction at document ingest |
| `ASKNEXA_OCR_LANGUAGES` | `eng` | Tesseract language pack(s), e.g. `eng+fra` |
| `ASKNEXA_PRESENTATION_ENABLED` | `true` | Enable Presentation Builder |
| `ASKNEXA_PRESENTATION_DEFAULT_MAX_SLIDES` | `30` | Default max slides (admin can override in Settings) |

---

## Updating AskNexa

1. Pull or copy the updated AskNexa directory to target server
2. `sudo systemctl restart asknexa`
3. Hard-refresh browser (`Ctrl+Shift+R`)
4. **All users must logout and login again** after security/isolation updates

For major version upgrades (new Python packages or bundle):

1. Prepare updated bundle on dev machine (or run `download_bundle_linux.sh` on target if online)
2. `rm -rf venv` (if Python or OS changed)
3. `bash scripts/install.sh`
4. `sudo systemctl restart asknexa`

---

## Developer Documentation

See **[DEVELOPER.md](DEVELOPER.md)** for:
- Customizing the UI (`backend/static/` and `frontend/`)
- Customizing the backend (RAG, API, models, marketing templates)
- **Presentation Builder** — templates, narration, debugging, API
- Local development setup
- API reference overview
- Second-instance (dev2) deployment and systemd troubleshooting

**New to the project?** Read **[How AskNexa Works](docs/HOW-ASKNEXA-WORKS.md)** — a layman-friendly guide with diagrams explaining every feature (no code required).

**Presentation projects:** [docs/PRESENTATION-PROJECTS.md](docs/PRESENTATION-PROJECTS.md) — export/import project files on the user's computer.

**Client demo deck:** [docs/AskNexa-Client-Demo.pptx](docs/AskNexa-Client-Demo.pptx) — use cases, features, vs Notebook LM, limitations, HW requirements (regenerate with `python3 scripts/build_client_demo_pptx.py`).

---

## License

Proprietary — AskNexa internal use.
