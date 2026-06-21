from __future__ import annotations

"""AskNexa embedding service using sentence-transformers (offline CPU)."""

from pathlib import Path

from sentence_transformers import SentenceTransformer

from app.config import get_settings

settings = get_settings()

_model: SentenceTransformer | None = None


def get_embedding_model() -> SentenceTransformer:
    """Load AskNexa embedding model from local path or HuggingFace cache."""
    global _model
    if _model is None:
        model_path = settings.embedding_model_path
        if model_path.exists():
            _model = SentenceTransformer(str(model_path))
        else:
            _model = SentenceTransformer(settings.embedding_model)
    return _model


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Generate embeddings for AskNexa document chunks."""
    if not texts:
        return []
    model = get_embedding_model()
    embeddings = model.encode(texts, show_progress_bar=False, convert_to_numpy=True)
    return embeddings.tolist()


def embed_query(query: str) -> list[float]:
    """Generate embedding for an AskNexa search query."""
    model = get_embedding_model()
    embedding = model.encode([query], show_progress_bar=False, convert_to_numpy=True)
    return embedding[0].tolist()
