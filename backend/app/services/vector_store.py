from __future__ import annotations

"""AskNexa vector store using ChromaDB for offline RAG retrieval."""

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import get_settings
from app.services.embeddings import embed_query, embed_texts

settings = get_settings()

COLLECTION_NAME = "asknexa_documents"

_client: chromadb.ClientAPI | None = None
_collection = None


def get_chroma_collection():
    """Get or create the AskNexa ChromaDB collection."""
    global _client, _collection
    if _collection is None:
        settings.chroma_dir.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(
            path=str(settings.chroma_dir),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        _collection = _client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
    return _collection


def _user_filter(user_id: int) -> dict:
    """ChromaDB metadata filter scoped to an AskNexa user."""
    return {"user_id": str(user_id)}


def get_indexed_chunk_count(user_id: int) -> int:
    """Return indexed chunks for a specific AskNexa user."""
    try:
        collection = get_chroma_collection()
        result = collection.get(where=_user_filter(user_id), include=[])
        return len(result["ids"]) if result["ids"] else 0
    except Exception:
        return 0


def add_document_chunks(
    document_id: int,
    user_id: int,
    chunks: list[str],
    metadata: dict | None = None,
) -> None:
    """Index document chunks into AskNexa vector store for a specific user."""
    if not chunks:
        return

    collection = get_chroma_collection()
    embeddings = embed_texts(chunks)
    ids = [f"user_{user_id}_doc_{document_id}_chunk_{i}" for i in range(len(chunks))]
    base_meta = metadata or {}
    metadatas = [
        {
            "user_id": str(user_id),
            "document_id": str(document_id),
            "chunk_index": i,
            "filename": str(base_meta.get("filename", "")),
            "file_type": str(base_meta.get("file_type", "")),
        }
        for i in range(len(chunks))
    ]

    collection.add(ids=ids, embeddings=embeddings, documents=chunks, metadatas=metadatas)


def delete_document_chunks(document_id: int, user_id: int | None = None) -> None:
    """Remove all chunks for a document from AskNexa vector store.

    Uses document_id only in the ChromaDB filter — document IDs are globally
    unique in SQLite, and ChromaDB rejects multi-key where clauses without $and.
    """
    collection = get_chroma_collection()
    existing = collection.get(where={"document_id": str(document_id)})
    if not existing["ids"]:
        return

    ids_to_delete = existing["ids"]
    if user_id is not None and existing.get("metadatas"):
        ids_to_delete = [
            chunk_id
            for chunk_id, meta in zip(existing["ids"], existing["metadatas"])
            if meta and meta.get("user_id") == str(user_id)
        ]
        if not ids_to_delete:
            return

    collection.delete(ids=ids_to_delete)


def _fallback_chunks(collection, user_id: int, limit: int = 5) -> list[dict]:
    """Return sample chunks for a user when semantic search finds no match."""
    sample = collection.get(
        where=_user_filter(user_id),
        limit=limit,
        include=["documents", "metadatas"],
    )
    chunks = []
    if sample["documents"]:
        for i, doc in enumerate(sample["documents"]):
            chunks.append(
                {
                    "text": doc,
                    "metadata": sample["metadatas"][i] if sample["metadatas"] else {},
                    "distance": None,
                }
            )
    return chunks


def search_similar(query: str, user_id: int, top_k: int | None = None) -> list[dict]:
    """Retrieve top-k similar chunks for an AskNexa query scoped to one user."""
    k = top_k or settings.top_k_results
    collection = get_chroma_collection()
    user_count = get_indexed_chunk_count(user_id)

    if user_count == 0:
        return []

    query_embedding = embed_query(query)
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(k, user_count),
        where=_user_filter(user_id),
        include=["documents", "metadatas", "distances"],
    )

    chunks = []
    if results["documents"] and results["documents"][0]:
        for i, doc in enumerate(results["documents"][0]):
            if not doc or not doc.strip():
                continue
            distance = results["distances"][0][i] if results["distances"] else None
            chunks.append(
                {
                    "text": doc,
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "distance": distance,
                }
            )

    if not chunks and user_count > 0:
        chunks = _fallback_chunks(collection, user_id, limit=k)

    return chunks
