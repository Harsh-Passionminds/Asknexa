# Changelog

All notable changes to AskNexa are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and AskNexa adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **Presentation projects (client-side)** — Export / Import `.asknexa-project.json` on user's machine; optional template embed (≤ 8 MB); custom **output .pptx filename**
- API: `output_filename` on `POST /presentations/generate`; `GET /presentations/templates/{id}/download`

## [1.2.0] - 2026-06-26

### Added

- **Presentation Builder** — standalone sidebar feature to generate `.pptx` slide decks offline
  - Optional custom `.pptx` template (validated for Title + Content layout) or default **black slide theme**
  - Per-slide title, body text (one bullet per line), and **optional narrator text**
  - Optional per-slide narration via Piper TTS (same engine as Text to Audio); WAV embedded in slides
  - Slide builder UI: add slides, reorder (↑↓), edit, delete; layman-friendly generation progress
  - API: `GET /presentations/config`, `POST /presentations/templates/upload`, `POST /presentations/generate`, `GET /presentations/{job_id}/download`
  - Admin: `GET/PUT /admin/presentation-settings` — configurable max slides per presentation (default 30)
  - Job debug metadata in `data/presentations/user_{id}/jobs/{job_id}/meta.json` (`slides_with_narration`, `audio_files`)
- Dependency: `python-pptx` for offline PowerPoint generation
- `ASKNEXA_SERVICE_NAME` in `install.sh` for multi-instance systemd units (e.g. `asknexa-dev2`)
- Install script validates `uvicorn` exists before registering systemd service

### Changed

- TTS readiness checks use **any available voice** (not all four required) for Text to Audio and presentation narration
- Narration speaker icon: larger (1″), bottom-right from slide dimensions, brought to front on custom templates
- `install.sh` creates `data/presentations/` directory

### Fixed

- Presentation narration error messages now explain Piper/voice setup instead of generic failures
- Multi-instance dev2: documented `status=203/EXEC` (missing venv/uvicorn) in DEVELOPER.md

### Notes

- **Microsoft PowerPoint (desktop)** is the supported viewer for embedded narration
- **Google Drive / Google Slides** does not reliably preserve or play embedded PPTX audio
- After upgrade: re-run `install.sh` or `pip install` so `python-pptx` is in venv; restart service

### Added (prior unreleased — section-aware RAG)

- **Section-aware document preprocessing** — DOCX headings, PDF/text heuristics, section-first chunking with TOC cache (`section_index` on documents)
- **Synthesis pipeline** for long-form content (presentations, brochures, website copy in chat): map sections → harvest verified facts → compose grounded output → optional suggested enhancement
- **Hybrid retrieval** — semantic search with keyword/section boosting for product names and section titles
- **Per-section retrieval** during synthesis (configurable chunks per section)
- **Fact verification** — removes document claims whose quotes cannot be matched to source chunks
- Chat options: **Add suggested content** and **Show sources**
- API: `GET /documents/{id}/outline` — section map and keywords for indexed documents
- API: `POST /documents/{id}/reindex` — re-index existing file with latest pipeline (no re-upload)
- Chat response fields: `synthesis_mode`, `coverage_report`

### Changed

- RAG Q&A uses lower temperature (0.2) and stricter grounded prompts
- Re-upload existing documents recommended to populate section index and enriched chunk metadata

## [1.1.0] - 2026-06-20

### Added

- **Text to Audio** — standalone feature (not tied to chat) for converting user text to downloadable WAV speech
- American and British English voices (male and female) via offline Piper TTS
- UI panel with accent, voice gender, and speed controls; preferences saved in browser local storage
- Background synthesis with progress polling and in-browser preview + download
- API routes: `GET /api/tts/config`, `GET /api/tts/voices`, `POST /api/tts/synthesize`, `GET /api/tts/{job_id}/download`
- Bundle script downloads Piper binary and four voice models for offline Linux deployment
- Admin health check reports TTS engine readiness

### Fixed

- **Document upload ChromaDB error** — `delete_document_chunks` no longer passes multiple keys in a Chroma `where` clause (`document_id` + `user_id`), which caused indexing to fail with "Expected where to have exactly one operator"

## [1.0.1] - 2026-06-20

### Fixed

- **Per-user isolation** — users can no longer see each other's chat sessions, uploaded documents, or RAG search results
- Document list API now filters by `uploaded_by` (current user only)
- Document delete restricted to document owner (403 for other users)
- ChromaDB vector search scoped by `user_id` metadata on all queries and fallbacks
- RAG and marketing content generation use only the logged-in user's indexed documents
- Chat sessions on logout/login — UI clears previous user's session list and messages
- Document list UI cleared on login/logout to prevent stale HTML from previous user

### Changed

- JWT tokens now include `uid` (user id) for reliable per-user identity
- Uploads stored per user under `data/uploads/user_{id}/`
- Document API responses include `uploaded_by` field
- Document list API returns `Cache-Control: no-store` to prevent browser caching
- Static and React UIs filter documents client-side by `uploaded_by` as defense-in-depth
- Admin health `indexed_chunks` shows count for the logged-in admin only (not global)
- Added `backend/app/core/documents.py` with shared ownership helpers

### Notes

- After upgrading to 1.0.1, all users must **logout and re-login** to get new JWT tokens
- Documents indexed before 1.0.1 without `user_id` in ChromaDB should be **re-uploaded** per user

## [1.0.0] - 2026-06-20

**Initial release of AskNexa** — offline RAG-based AI chatbot for document processing and marketing content generation on CPU-only Linux servers.

### Added

#### Core Application
- FastAPI backend with JWT authentication and role-based access control
- Admin user bootstrap (`admin` / `AskNexa@Admin123`) with forced password change on first login
- Multi-format document ingestion: PDF, DOCX, TXT, XLSX, CSV
- ChromaDB vector store with sentence-transformer embeddings (`all-MiniLM-L6-v2`)
- Ollama integration for local CPU LLM inference (`llama3.2:3b` default)
- RAG-powered chat with reusable session history
- Marketing content generation templates: LinkedIn posts, brochures, flyers, website content, email campaigns
- SQLite database for users, sessions, and document metadata

#### User Interface
- **Bundled static UI** (`backend/static/`) — production-ready, no npm/Node.js required on target
- Optional React + Vite frontend (`frontend/`) — used when `frontend/dist` is built
- Chat interface with session sidebar and "Use uploaded documents (RAG)" toggle
- Document manager with upload progress, success messages, and chunk counts
- Admin panel: user management, LLM model selection, system health, indexed chunk count
- Progress tracking for all UI operations (upload, chat, admin actions)

#### Security & Roles
- Admin users see detailed internal error messages
- Regular users see generic success/failure messages only
- JWT-based session authentication with bcrypt password hashing

#### Installation & Deployment
- `scripts/download_bundle.sh` — prepare offline bundle on dev machine (Linux wheels)
- `scripts/download_bundle_docker.sh` — download Linux packages via Docker (recommended on macOS)
- `scripts/download_bundle_linux.sh` — download packages directly on Linux with internet
- `scripts/install.sh` — install on target server with venv, offline pip, and systemd service
- `scripts/start_dev.sh` — local development server
- Offline Python package bundle (`bundle/offline-packages/`)
- Ollama model bundling (`bundle/ollama-models/`)
- Systemd service (`asknexa.service`) for production deployment
- Bundle manifest with target Python version tracking

#### RAG & Retrieval
- Document chunking with configurable size and overlap
- Semantic search via ChromaDB cosine similarity
- Fallback chunk retrieval when semantic match is weak
- RAG system prompt optimized to prevent "cannot access file" LLM responses
- Progress polling API (`/api/progress/{id}/status`) for reliable UI updates

### Technical Notes (Initial Release)

- Target platform: Linux x86_64, Python 3.10–3.12, no GPU required
- UI serving priority: `frontend/dist` → `backend/static` → API-only fallback
- ChromaDB metadata uses string types for cross-version compatibility
- Python 3.9+ compatibility via `from __future__ import annotations` in backend modules

[1.0.1]: https://github.com/your-org/AskNexa/releases/tag/v1.0.1
[1.0.0]: https://github.com/your-org/AskNexa/releases/tag/v1.0.0
