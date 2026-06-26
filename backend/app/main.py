from __future__ import annotations

"""AskNexa FastAPI application entry point."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import admin, auth, chat, documents, presentations, progress, tts
from app.config import INSTALL_ROOT, get_settings
from app.database import init_db
from app.services.bootstrap import bootstrap_admin, bootstrap_settings

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """AskNexa startup and shutdown lifecycle."""
    await init_db()
    from app.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        await bootstrap_admin(db)
        await bootstrap_settings(db)
        await db.commit()

    from app.services.tts_service import cleanup_expired_jobs
    from app.services.presentation_service import cleanup_expired_jobs as cleanup_presentation_jobs

    cleanup_expired_jobs()
    cleanup_presentation_jobs()

    yield


app = FastAPI(
    title="AskNexa",
    description="AskNexa - Offline RAG-based AI chatbot for document processing and marketing content generation",
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(progress.router, prefix="/api")
app.include_router(tts.router, prefix="/api")
app.include_router(presentations.router, prefix="/api")


@app.get("/api/health")
async def health_check():
    """AskNexa health check endpoint."""
    return {"status": "ok", "app": "AskNexa", "version": settings.app_version}


def _resolve_static_dir() -> Path | None:
    """Return AskNexa UI directory: built React dist, or bundled backend/static fallback."""
    for path in (
        INSTALL_ROOT / "frontend" / "dist",
        Path(__file__).resolve().parent.parent / "static",
    ):
        if (path / "index.html").exists():
            return path
    return None


static_dir = _resolve_static_dir()
if static_dir:
    app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="asknexa-ui")
