from __future__ import annotations

"""AskNexa synthesis pipeline: map → harvest → compose → verify."""

import json
import re
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.services.chat_progress import ensure_not_cancelled, report, section_progress_message
from app.services.llm import ollama_service
from app.services.retrieval import (
    load_document_keywords,
    load_document_sections,
    retrieve_for_section,
)

settings = get_settings()


@dataclass
class HarvestedFact:
    fact: str
    section: str
    filename: str
    source_id: str
    quote: str


GROUNDED_COMPOSE_SYSTEM = """You are AskNexa, a precise document content writer.

RULES:
1. Use ONLY the verified facts provided below for all factual statements.
2. Do not invent product specs, client names, certifications, numbers, or capabilities.
3. Organize output clearly with headings and bullet points.
4. Every factual block must stay faithful to the provided facts.
5. If facts for a section are sparse, keep that section brief rather than guessing."""

ENHANCEMENT_SYSTEM = """You are AskNexa, a marketing content assistant.

Create OPTIONAL enhancement content that is clearly NOT from source documents.
Allowed: illustrative case study templates, vision statements, transitions, thank-you slides.
Forbidden: presenting invented content as company fact, fake client names as real customers, or product specs."""

QA_GROUNDED_SYSTEM = """You are AskNexa, an offline document assistant.

RULES:
1. Use ONLY the document excerpts provided.
2. Never invent facts, specs, client names, or examples not in the excerpts.
3. If information is missing, say what is missing.
4. Use previous conversation for follow-up questions.
5. Separate any optional illustrative suggestions under a heading:
   'Suggested content (not from source document)'."""


def _extract_json_array(text: str) -> list[dict]:
    text = text.strip()
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("facts"), list):
            return data["facts"]
    except json.JSONDecodeError:
        pass

    match = re.search(r"\[[\s\S]*\]", text)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, list):
                return data
        except json.JSONDecodeError:
            pass
    return []


def _format_chunks_for_prompt(chunks: list[dict]) -> str:
    parts = []
    for chunk in chunks:
        chunk_id = chunk.get("id") or f"chunk_{chunk['metadata'].get('chunk_index', 0)}"
        section = chunk["metadata"].get("section_title", "Document")
        filename = chunk["metadata"].get("filename", "")
        parts.append(f"[{chunk_id} | {section} | {filename}]\n{chunk['text']}")
    return "\n\n".join(parts)


async def harvest_section_facts(
    section: dict,
    chunks: list[dict],
    model: str,
    operation_id: str | None = None,
) -> list[HarvestedFact]:
    if not chunks:
        return []

    prompt = (
        "Extract factual statements ONLY from the excerpts below.\n"
        "Return a JSON array. Each item must have keys: fact, source_id, quote.\n"
        "- fact: concise factual statement\n"
        "- source_id: chunk id from bracket prefix\n"
        "- quote: short verbatim snippet from the excerpt supporting the fact\n"
        "If there are no facts, return [].\n\n"
        f"Section: {section['title']}\n\n"
        f"{_format_chunks_for_prompt(chunks)}"
    )
    raw = await ollama_service.generate(
        prompt,
        model=model,
        system="You extract facts from documents. Output valid JSON only. Do not invent facts.",
        temperature=settings.rag_fact_temperature,
        operation_id=operation_id,
    )
    facts_raw = _extract_json_array(raw)
    harvested: list[HarvestedFact] = []
    for item in facts_raw:
        if not isinstance(item, dict):
            continue
        fact = str(item.get("fact", "")).strip()
        quote = str(item.get("quote", "")).strip()
        source_id = str(item.get("source_id", "")).strip()
        if not fact:
            continue
        harvested.append(
            HarvestedFact(
                fact=fact,
                section=section["title"],
                filename=section.get("filename", ""),
                source_id=source_id,
                quote=quote,
            )
        )
    return harvested


def verify_facts(facts: list[HarvestedFact], chunks: list[dict]) -> tuple[list[HarvestedFact], list[str]]:
    """Keep only facts with quotes found in source chunk text."""
    chunk_text_by_id = {}
    for chunk in chunks:
        chunk_id = chunk.get("id") or f"chunk_{chunk['metadata'].get('chunk_index', 0)}"
        chunk_text_by_id[chunk_id] = chunk["text"]
        chunk_text_by_id[str(chunk["metadata"].get("chunk_index", ""))] = chunk["text"]

    verified: list[HarvestedFact] = []
    warnings: list[str] = []
    for fact in facts:
        source_text = chunk_text_by_id.get(fact.source_id, "")
        if not source_text:
            for chunk in chunks:
                if fact.quote and fact.quote.lower() in chunk["text"].lower():
                    source_text = chunk["text"]
                    fact.source_id = chunk.get("id") or fact.source_id
                    break
        if fact.quote and source_text and fact.quote.lower() in source_text.lower():
            verified.append(fact)
        elif fact.quote and any(fact.quote.lower() in text.lower() for text in chunk_text_by_id.values()):
            verified.append(fact)
        else:
            warnings.append(f"Removed unverified fact in '{fact.section}': {fact.fact[:80]}")
    return verified, warnings


def _format_facts_for_compose(facts: list[HarvestedFact], show_sources: bool) -> str:
    grouped: dict[str, list[HarvestedFact]] = {}
    for fact in facts:
        grouped.setdefault(fact.section, []).append(fact)

    parts = []
    for section, section_facts in grouped.items():
        lines = [f"### {section}"]
        for fact in section_facts:
            line = f"- {fact.fact}"
            if show_sources:
                line += f" (Source: {fact.filename} / {fact.section})"
            lines.append(line)
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


PRESENTATION_COMPOSE_SYSTEM = """You are AskNexa, creating slide decks from verified document facts.

RULES:
1. Use ONLY the verified facts for all factual slide content.
2. Do not invent product specs, client names, certifications, numbers, or capabilities.
3. Output EXACTLY one fenced code block with language tag asknexa-presentation containing valid JSON only.
4. Do not write any text before or after the code block.
5. JSON keys: project_name (string), output_filename (string ending in .pptx), slides (array).
6. Each slide object must include:
   - title (string): slide title
   - body (string): slide main text as bullet points (use • or -)
   - narrator_text (string): short spoken explanation of the bullet points on that slide
7. Every slide must have a title and body. Prefer narrator_text on every slide.
8. Cover major sections that have facts. Do not add slides with invented facts."""


async def compose_presentation_output(
    user_request: str,
    facts: list[HarvestedFact],
    model: str,
    *,
    max_slides: int,
    operation_id: str | None = None,
):
    from app.services.presentation_project_parser import (
        PresentationLimits,
        finalize_presentation_chat_storage,
    )

    facts_text = _format_facts_for_compose(facts, show_sources=False)
    prompt = (
        f"User request:\n{user_request}\n\n"
        "Verified facts grouped by document section:\n"
        f"{facts_text}\n\n"
        f"Create a slide deck with at most {max_slides} slides using ONLY these facts.\n"
        "Respond with a single ```asknexa-presentation JSON block only (no other text). Example shape:\n"
        "{\n"
        '  "project_name": "Short deck title",\n'
        '  "output_filename": "Short-deck-title.pptx",\n'
        '  "slides": [\n'
        '    {"title": "Slide title", "body": "• Point one\\n• Point two", "narrator_text": "Spoken explanation of these points."}\n'
        "  ]\n"
        "}\n"
        "narrator_text should explain the bullet points on that slide."
    )
    raw = await ollama_service.generate(
        prompt,
        model=model,
        system=PRESENTATION_COMPOSE_SYSTEM,
        temperature=settings.rag_compose_temperature,
        operation_id=operation_id,
    )
    return finalize_presentation_chat_storage(
        raw,
        limits=PresentationLimits.from_settings(max_slides=max_slides),
    )


async def compose_grounded_output(
    user_request: str,
    facts: list[HarvestedFact],
    model: str,
    show_sources: bool,
    operation_id: str | None = None,
) -> str:
    facts_text = _format_facts_for_compose(facts, show_sources)
    prompt = (
        f"User request:\n{user_request}\n\n"
        "Verified facts grouped by document section:\n"
        f"{facts_text}\n\n"
        "Create the requested grounded content using ONLY these facts.\n"
        "Start with a heading: '## Grounded content (from documents)'.\n"
        "Cover every section that has facts. Do not skip product or portfolio sections when facts exist."
    )
    return await ollama_service.generate(
        prompt,
        model=model,
        system=GROUNDED_COMPOSE_SYSTEM,
        temperature=settings.rag_compose_temperature,
        operation_id=operation_id,
    )


async def compose_enhancement_output(
    user_request: str,
    grounded: str,
    model: str,
    operation_id: str | None = None,
) -> str:
    prompt = (
        f"User request:\n{user_request}\n\n"
        "Grounded content already created:\n"
        f"{grounded[:3000]}\n\n"
        "Add optional enhancement content such as illustrative case study slides, vision statements, "
        "or transition slides. Mark clearly that this content is NOT from source documents."
    )
    return await ollama_service.generate(
        prompt,
        model=model,
        system=ENHANCEMENT_SYSTEM,
        temperature=settings.rag_enhancement_temperature,
        operation_id=operation_id,
    )


async def run_synthesis_pipeline(
    db: AsyncSession,
    user_id: int,
    message: str,
    document_ids: list[int],
    model: str,
    include_suggested: bool = True,
    show_sources: bool = True,
    operation_id: str | None = None,
    output_mode: str = "markdown",
) -> tuple[str, list[str], str | None]:
    await report(operation_id, 15, "Reviewing sections in your documents…")
    sections = await load_document_sections(db, document_ids, user_id)
    keywords = await load_document_keywords(db, document_ids, user_id)
    coverage: list[str] = []
    all_chunks: list[dict] = []
    all_facts: list[HarvestedFact] = []

    if not sections:
        coverage.append("No section index found — using enhanced retrieval fallback.")
        await report(operation_id, 30, "Reading your selected documents…")
        from app.services.retrieval import retrieve_for_qa

        chunks = retrieve_for_qa(message, user_id, document_ids, keywords)
        pseudo_section = {"title": "Document", "filename": "", "document_id": document_ids[0]}
        await report(operation_id, 50, "Pulling out key facts…")
        facts = await harvest_section_facts(pseudo_section, chunks, model, operation_id)
        verified, warnings = verify_facts(facts, chunks)
        coverage.extend(warnings)
        all_facts = verified
        all_chunks = chunks
    else:
        total = max(len(sections), 1)
        for index, section in enumerate(sections, start=1):
            ensure_not_cancelled(operation_id)
            pct = 20 + (index / total) * 45
            await report(
                operation_id,
                pct,
                section_progress_message(index, total, section["title"]),
            )
            chunks = retrieve_for_section(section, message, user_id, keywords)
            all_chunks.extend(chunks)
            if not chunks:
                coverage.append(f"SKIPPED (no chunks): {section['title']}")
                continue
            facts = await harvest_section_facts(section, chunks, model, operation_id)
            verified, warnings = verify_facts(facts, chunks)
            coverage.extend(warnings)
            all_facts.extend(verified)
            coverage.append(f"COVERED: {section['title']} ({len(verified)} verified facts)")

    if not all_facts:
        return (
            "## Grounded content (from documents)\n\n"
            "No verifiable facts could be extracted from the selected documents for this request. "
            "Try selecting the master content file, re-uploading it to refresh section indexing, "
            "or asking about a specific section (e.g. Product Portfolio / KL Series).",
            coverage,
            None,
        )

    await report(operation_id, 78, "Writing your content…")
    if output_mode == "presentation":
        from app.services.presentation_service import get_max_presentation_slides

        max_slides = await get_max_presentation_slides(db)
        storage = await compose_presentation_output(
            message,
            all_facts,
            model,
            max_slides=max_slides,
            operation_id=operation_id,
        )
        return storage.display_content, coverage, storage.export_json

    grounded = await compose_grounded_output(message, all_facts, model, show_sources, operation_id)
    output_parts = [grounded]

    if include_suggested:
        await report(operation_id, 88, "Adding optional suggestions…")
        enhancement = await compose_enhancement_output(message, grounded, model, operation_id)
        output_parts.append(
            "## Suggested enhancement content (not from source document)\n\n" + enhancement.strip()
        )

    return "\n\n".join(output_parts), coverage, None


def build_qa_prompt(
    message: str,
    context: str,
    history_text: str | None = None,
) -> str:
    prompt = (
        "=== DOCUMENT EXCERPTS (from uploaded files) ===\n"
        f"{context}\n"
        "=== END DOCUMENT EXCERPTS ===\n\n"
        f"Question: {message}\n\n"
        "Answer using only the excerpts above. "
        "If you add optional illustrative suggestions, place them under "
        "'Suggested content (not from source document)'."
    )
    if history_text:
        prompt = f"Previous conversation:\n{history_text}\n\n{prompt}"
    return prompt
