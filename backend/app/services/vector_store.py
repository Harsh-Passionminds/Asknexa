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


def get_indexed_chunk_count() -> int:
    """Return total indexed chunks in AskNexa vector store."""
    try:
        return get_chroma_collection().count()
    except Exception:
        return 0


def add_document_chunks(
    document_id: int,
    chunks: list[str],
    metadata: dict | None = None,
) -> None:
    """Index document chunks into AskNexa vector store."""
    if not chunks:
        return

    collection = get_chroma_collection()
    embeddings = embed_texts(chunks)
    ids = [f"doc_{document_id}_chunk_{i}" for i in range(len(chunks))]
    base_meta = metadata or {}
    metadatas = [
        {
            "document_id": str(document_id),
            "chunk_index": i,
            "filename": str(base_meta.get("filename", "")),
            "file_type": str(base_meta.get("file_type", "")),
        }
        for i in range(len(chunks))
    ]

    collection.add(ids=ids, embeddings=embeddings, documents=chunks, metadatas=metadatas)


def delete_document_chunks(document_id: int) -> None:
    """Remove all chunks for a document from AskNexa vector store."""
    collection = get_chroma_collection()
    existing = collection.get(where={"document_id": str(document_id)})
    if existing["ids"]:
        collection.delete(ids=existing["ids"])


def _fallback_chunks(collection, limit: int = 5) -> list[dict]:
    """Return sample chunks when semantic search finds no match."""
    sample = collection.get(limit=limit, include=["documents", "metadatas"])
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


def search_similar(query: str, top_k: int | None = None) -> list[dict]:
    """Retrieve top-k similar chunks for an AskNexa query."""
    k = top_k or settings.top_k_results
    collection = get_chroma_collection()

    if collection.count() == 0:
        return []

    query_embedding = embed_query(query)
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(k, collection.count()),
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

    # Fallback: if semantic search returns nothing but index has data, use sample chunks
    if not chunks and collection.count() > 0:
        chunks = _fallback_chunks(collection, limit=k)

    return chunks
