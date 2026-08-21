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
    app_version: str = "1.4.1"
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
    # ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_base_url: str = "http://ollama:11434"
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
    section_chunk_size: int = 1000
    section_chunk_overlap: int = 128
    top_k_results: int = 8
    synthesis_chunks_per_section: int = 8
    synthesis_max_sections: int = 24
    rag_fact_temperature: float = 0.15
    rag_compose_temperature: float = 0.25
    rag_enhancement_temperature: float = 0.65
    rag_qa_temperature: float = 0.2

    # CORS for local frontend
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080"]

    # Text-to-speech (Piper, offline CPU)
    tts_enabled: bool = True
    tts_dir: Path = INSTALL_ROOT / "data" / "tts"
    tts_models_dir: Path = INSTALL_ROOT / "models" / "tts"
    tts_piper_binary: Path = INSTALL_ROOT / "models" / "piper" / "piper"
    tts_max_chars: int = 3000
    tts_min_speed: float = 0.75
    tts_max_speed: float = 1.25
    tts_default_speed: float = 1.0
    tts_default_voice_id: str = "en_us_female"
    tts_output_format: str = "wav"
    tts_timeout_seconds: int = 600
    tts_job_ttl_hours: int = 24

    # OCR (Tesseract at ingest time; CPU-only)
    ocr_enabled: bool = True
    ocr_languages: str = "eng"
    ocr_tesseract_cmd: str = ""
    ocr_min_mean_confidence: float = 75.0
    ocr_min_word_confidence: float = 60.0
    ocr_min_chars: int = 15
    ocr_min_word_quality_ratio: float = 0.5
    ocr_skip_small_images_px: int = 80
    ocr_max_images_per_document: int = 50

    # Presentation builder (offline, python-pptx + optional Piper audio)
    presentation_enabled: bool = True
    presentation_dir: Path = INSTALL_ROOT / "data" / "presentations"
    presentation_max_template_mb: int = 25
    presentation_default_max_slides: int = 30
    presentation_max_title_chars: int = 200
    presentation_max_body_chars: int = 4000
    presentation_title_font_pt: int = 32
    presentation_body_font_pt: int = 18
    presentation_job_ttl_hours: int = 24


@lru_cache
def get_settings() -> Settings:
    """Return cached AskNexa settings instance."""
    return Settings()
