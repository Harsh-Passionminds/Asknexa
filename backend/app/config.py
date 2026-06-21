from __future__ import annotations

"""AskNexa configuration settings."""

from pathlib import Path
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

# AskNexa install root directory
INSTALL_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """AskNexa application settings loaded from environment or defaults."""

    model_config = SettingsConfigDict(env_prefix="ASKNEXA_", env_file=".env")

    app_name: str = "AskNexa"
    app_version: str = "1.0.1"
    secret_key: str = "asknexa-change-me-in-production-use-openssl-rand"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 480

    # Paths relative to AskNexa install root
    data_dir: Path = INSTALL_ROOT / "data"
    uploads_dir: Path = INSTALL_ROOT / "data" / "uploads"
    chroma_dir: Path = INSTALL_ROOT / "data" / "chroma"
    models_dir: Path = INSTALL_ROOT / "models"
    db_path: Path = INSTALL_ROOT / "data" / "asknexa.db"

    # Default admin bootstrap credentials (must change on first login)
    default_admin_username: str = "admin"
    default_admin_password: str = "AskNexa@Admin123"

    # Ollama LLM settings (CPU-optimized models for offline Linux servers)
    ollama_base_url: str = "http://127.0.0.1:11434"
    default_llm_model: str = "llama3.2:3b"
    available_llm_models: list[str] = [
        "llama3.2:3b",
        "phi3:mini",
        "qwen2.5:3b",
        "gemma2:2b",
    ]

    # Embedding model (sentence-transformers, CPU-friendly)
    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_model_path: Path = INSTALL_ROOT / "models" / "embeddings" / "all-MiniLM-L6-v2"

    # RAG settings
    chunk_size: int = 512
    chunk_overlap: int = 64
    top_k_results: int = 8

    # CORS for local frontend
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080"]


@lru_cache
def get_settings() -> Settings:
    """Return cached AskNexa settings instance."""
    return Settings()
