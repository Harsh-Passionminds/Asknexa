from __future__ import annotations

"""AskNexa vector store using ChromaDB for offline RAG retrieval."""

import re
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import get_settings
from app.services.embeddings import embed_query, embed_texts
from app.services.section_chunker import IndexedChunk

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
    return {"user_id": str(user_id)}


def _document_ids_filter(document_ids: list[int]) -> dict:
    if len(document_ids) == 1:
        return {"document_id": str(document_ids[0])}
    return {"document_id": {"$in": [str(doc_id) for doc_id in document_ids]}}


def _search_filter(user_id: int, document_ids: list[int] | None = None) -> dict:
    if document_ids:
        return _document_ids_filter(document_ids)
    return _user_filter(user_id)


def _chunk_dict(
    text: str,
    metadata: dict[str, Any],
    distance: float | None = None,
    chunk_id: str | None = None,
) -> dict:
    return {
        "id": chunk_id,
        "text": text,
        "metadata": metadata or {},
        "distance": distance,
    }


def get_indexed_chunk_count(user_id: int, document_ids: list[int] | None = None) -> int:
    try:
        collection = get_chroma_collection()
        result = collection.get(where=_search_filter(user_id, document_ids), include=[])
        return len(result["ids"]) if result["ids"] else 0
    except Exception:
        return 0


def add_document_chunks(
    document_id: int,
    user_id: int,
    chunks: list[str] | list[IndexedChunk],
    metadata: dict | None = None,
) -> None:
    """Index document chunks into AskNexa vector store."""
    if not chunks:
        return

    collection = get_chroma_collection()
    texts: list[str] = []
    metadatas: list[dict] = []

    if chunks and isinstance(chunks[0], IndexedChunk):
        indexed: list[IndexedChunk] = chunks  # type: ignore[assignment]
        for chunk in indexed:
            texts.append(chunk.text)
            metadatas.append(
                {
                    "user_id": str(user_id),
                    "document_id": str(document_id),
                    "chunk_index": chunk.chunk_index,
                    "section_chunk_index": chunk.section_chunk_index,
                    "section_title": chunk.section_title[:200],
                    "heading_level": chunk.heading_level,
                    "page_number": str(chunk.page_number or ""),
                    "keywords": chunk.keywords[:500],
                    "filename": str((metadata or {}).get("filename", "")),
                    "file_type": str((metadata or {}).get("file_type", "")),
                }
            )
    else:
        base_meta = metadata or {}
        for i, text in enumerate(chunks):  # type: ignore[union-attr]
            texts.append(text)
            metadatas.append(
                {
                    "user_id": str(user_id),
                    "document_id": str(document_id),
                    "chunk_index": i,
                    "section_chunk_index": 0,
                    "section_title": "Document",
                    "heading_level": 0,
                    "page_number": "",
                    "keywords": "",
                    "filename": str(base_meta.get("filename", "")),
                    "file_type": str(base_meta.get("file_type", "")),
                }
            )

    embeddings = embed_texts(texts)
    ids = [f"user_{user_id}_doc_{document_id}_chunk_{meta['chunk_index']}" for meta in metadatas]
    collection.add(ids=ids, embeddings=embeddings, documents=texts, metadatas=metadatas)


def delete_document_chunks(document_id: int, user_id: int | None = None) -> None:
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


def list_document_chunks(
    document_id: int,
    user_id: int,
    section_title: str | None = None,
) -> list[dict]:
    """Return all chunks for a document, optionally filtered by section title."""
    collection = get_chroma_collection()
    result = collection.get(
        where={"document_id": str(document_id)},
        include=["documents", "metadatas"],
    )
    chunks: list[dict] = []
    if not result["documents"]:
        return chunks

    for chunk_id, doc, meta in zip(result["ids"], result["documents"], result["metadatas"] or []):
        if not doc or not meta:
            continue
        if meta.get("user_id") != str(user_id):
            continue
        if section_title and meta.get("section_title") != section_title:
            continue
        chunks.append(_chunk_dict(doc, meta, chunk_id=chunk_id))

    chunks.sort(key=lambda c: int(c["metadata"].get("chunk_index", 0)))
    return chunks


def _keyword_boost_score(query: str, chunk: dict, document_keywords: list[str] | None = None) -> float:
    text = chunk["text"].lower()
    meta = chunk.get("metadata") or {}
    score = 0.0
    query_terms = [t for t in re.split(r"\W+", query.lower()) if len(t) > 2]

    for term in query_terms:
        if term in text:
            score += 1.0
        section = str(meta.get("section_title", "")).lower()
        if term in section:
            score += 2.0
        keywords = str(meta.get("keywords", "")).lower()
        if term in keywords:
            score += 1.5

    if document_keywords:
        for kw in document_keywords:
            if kw.lower() in query.lower() and kw.lower() in text:
                score += 3.0

    distance = chunk.get("distance")
    if distance is not None:
        score += max(0.0, 1.0 - float(distance))
    return score


def _dedupe_chunks(chunks: list[dict]) -> list[dict]:
    seen: set[str] = set()
    unique: list[dict] = []
    for chunk in chunks:
        key = chunk.get("id") or chunk["text"][:120]
        if key in seen:
            continue
        seen.add(key)
        unique.append(chunk)
    return unique


def _fallback_chunks(
    collection,
    user_id: int,
    limit: int = 5,
    document_ids: list[int] | None = None,
) -> list[dict]:
    sample = collection.get(
        where=_search_filter(user_id, document_ids),
        limit=limit,
        include=["documents", "metadatas"],
    )
    chunks = []
    if sample["documents"]:
        for i, doc in enumerate(sample["documents"]):
            chunks.append(
                _chunk_dict(
                    doc,
                    sample["metadatas"][i] if sample["metadatas"] else {},
                    chunk_id=sample["ids"][i] if sample["ids"] else None,
                )
            )
    return chunks


def search_similar(
    query: str,
    user_id: int,
    top_k: int | None = None,
    document_ids: list[int] | None = None,
    section_title: str | None = None,
    document_keywords: list[str] | None = None,
    hybrid: bool = True,
) -> list[dict]:
    """Retrieve top-k similar chunks with optional section scope and hybrid ranking."""
    k = top_k or settings.top_k_results
    collection = get_chroma_collection()

    if section_title and document_ids and len(document_ids) == 1:
        section_chunks = list_document_chunks(document_ids[0], user_id, section_title=section_title)
        if section_chunks:
            if len(section_chunks) <= k:
                return section_chunks
            for chunk in section_chunks:
                chunk["distance"] = None
            section_chunks.sort(
                key=lambda c: _keyword_boost_score(query, c, document_keywords),
                reverse=True,
            )
            return section_chunks[:k]

    chunk_count = get_indexed_chunk_count(user_id, document_ids)
    if chunk_count == 0:
        return []

    fetch_k = min(max(k * 3, k), chunk_count) if hybrid else min(k, chunk_count)
    query_embedding = embed_query(query)
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=fetch_k,
        where=_search_filter(user_id, document_ids),
        include=["documents", "metadatas", "distances"],
    )

    chunks: list[dict] = []
    if results["documents"] and results["documents"][0]:
        for i, doc in enumerate(results["documents"][0]):
            if not doc or not doc.strip():
                continue
            meta = results["metadatas"][0][i] if results["metadatas"] else {}
            if section_title and meta.get("section_title") != section_title:
                continue
            chunks.append(
                _chunk_dict(
                    doc,
                    meta,
                    results["distances"][0][i] if results["distances"] else None,
                    chunk_id=results["ids"][0][i] if results["ids"] else None,
                )
            )

    if hybrid and chunks:
        chunks.sort(
            key=lambda c: _keyword_boost_score(query, c, document_keywords),
            reverse=True,
        )
        chunks = chunks[:k]
    elif chunks:
        chunks = chunks[:k]

    if not chunks and chunk_count > 0:
        chunks = _fallback_chunks(collection, user_id, limit=k, document_ids=document_ids)

    return _dedupe_chunks(chunks)


def get_chunk_by_id(chunk_id: str) -> dict | None:
    """Fetch a single chunk by Chroma id."""
    collection = get_chroma_collection()
    result = collection.get(ids=[chunk_id], include=["documents", "metadatas"])
    if not result["ids"]:
        return None
    return _chunk_dict(
        result["documents"][0],
        result["metadatas"][0] if result["metadatas"] else {},
        chunk_id=result["ids"][0],
    )
