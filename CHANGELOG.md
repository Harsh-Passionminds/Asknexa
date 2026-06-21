# Changelog

All notable changes to AskNexa are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and AskNexa adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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

[1.0.0]: https://github.com/your-org/AskNexa/releases/tag/v1.0.0
