# AskNexa RAG & Content Generation — Analysis

**Date:** June 2026  
**Context:** Testing AskNexa with a company master content file to generate a 10-slide company presentation. Observed gaps in product portfolio coverage, follow-up retrieval, and invented case study content.

This document captures root-cause analysis and recommendations. No code changes were made at the time of writing; it is intended for future product and engineering reference.

---

## Executive summary

AskNexa today is optimized for **focused Q&A** (“What is X in this document?”), not **full-document synthesis** (“Build a complete multi-section presentation from everything important”). Large master content files expose limitations in chunk retrieval, section coverage, and grounded generation.

| Observation | Root cause in current design |
|-------------|------------------------------|
| Product Portfolio missed | Top-8 semantic retrieval + query bias + non-section chunking |
| Follow-up says “can’t find products” | New search each turn; still only 8 chunks; product chunks may not rank high |
| Broad “create presentation” incomplete | No section mapping; single-pass retrieval |
| Invented case study slide | Creative generation + weak anti-hallucination rules + temperature 0.7 |

---

## How AskNexa retrieves content today

AskNexa does **not** read the full document on each request. It uses classic **top-K semantic search**:

| Setting | Current value | Effect |
|--------|----------------|--------|
| Chunk size | **512 characters** | Fixed-size splits, not section-aware |
| Chunk overlap | **64 characters** | Small overlap between chunks |
| Chunks retrieved per query | **8** (`top_k_results`) | Only 8 chunks go into the LLM prompt |
| Embedding model | `all-MiniLM-L6-v2` | General-purpose, not tuned for product names |
| LLM temperature | **0.7** | Allows some creative “filling in” |

**Relevant code/config:**

- `backend/app/config.py` — `chunk_size`, `chunk_overlap`, `top_k_results`
- `backend/app/services/chunker.py` — character-based splitting
- `backend/app/services/vector_store.py` — `search_similar()` top-K query
- `backend/app/services/rag_service.py` — builds prompt from retrieved excerpts
- `backend/app/services/llm.py` — Ollama chat with `temperature: 0.7`

For a large master content file (often **dozens or hundreds of chunks**), each chat turn only sees a **small, similarity-ranked slice** — typically well under 25% of the document, and often less in practice.

There is **no “scan the whole document first” step** for broad tasks like presentations, brochures, or website pages.

### RAG pipeline (simplified)

```
Upload file
    → document_processor.py   (extract plain text)
    → chunker.py                (512-char overlapping chunks)
    → embeddings.py             (sentence-transformers)
    → vector_store.py           (ChromaDB index)

Chat query
    → search_similar(query)     (top 8 chunks by cosine similarity)
    → rag_service.py            (DOCUMENT EXCERPTS in prompt)
    → llm.py                    (Ollama generate)
```

---

## Questions answered

### 1. Is AskNexa searching the complete document or only limited chunks?

**Only a limited number of chunks — currently 8 per query.**

Flow per message:

1. The user question is embedded.
2. ChromaDB returns the **8 most similar chunks** from the selected document(s).
3. Those excerpts are pasted into the prompt as `DOCUMENT EXCERPTS`.
4. The LLM generates from that subset only.

Example: a master file with 40–80 chunks means most of the document is **never seen** on that turn.

---

### 2. For broad requests (“create a 10-slide presentation”), does it first identify all major sections?

**No.** There is no section-discovery or outline phase today.

The system treats “Create a 10-slide company presentation from the master file” the same as any other question:

- One semantic search using the **whole prompt** as the query
- No table-of-contents extraction
- No per-section retrieval (Overview, Products, Services, etc.)
- No merge of results across sections

Output can look like a **generic company deck** (overview, facilities, services) while missing **Product Portfolio** — those chunks may not rank in the top 8 for that query embedding.

Marketing templates (`marketing_templates.py`) use the same `build_rag_context()` retrieval — they do not add section-aware behavior.

---

### 3. Why is Product Portfolio (KL Series, IMPETUS, etc.) being missed?

Likely a combination of factors:

#### A. Retrieval ranking bias

A query like “company presentation” semantically aligns more with:

- Company overview
- Engineering support
- Production facility
- Services

…than with dense product-spec language (technical details, applications, differentiators). Product chunks can rank **9th, 15th, 30th** and never reach the prompt.

#### B. Product names are hard for generic embeddings

Terms like **“KL Series”** and **“IMPETUS Series”** may not match well unless the query explicitly names them. A follow-up like “include product details” runs a **new** search — still only 8 chunks — and may again miss product sections.

#### C. Chunking is not section-aware

DOCX/PDF text is flattened into plain text, then split every **512 characters**. Headings like “Product Portfolio” are not preserved as structure. A product section can be:

- Split across chunks
- Mixed with unrelated text
- Weakly represented in any single chunk’s embedding

`document_processor.py` joins DOCX paragraphs with `\n\n` but does not retain heading hierarchy in chunk metadata.

#### D. Follow-ups don’t accumulate retrieved chunks

Conversation history (last **6 messages**) is included in the prompt, but **retrieved chunks are not accumulated** across turns. Each follow-up re-searches from scratch with the new question only.

#### E. Each turn is independent for retrieval

Even if early slides used overview chunks, a later question about products does not automatically pull product chunks unless the new query retrieves them.

---

### 4. Can we increase chunks or use section-based retrieval?

**Yes — both are sensible directions.** At the time of this analysis, neither exists as a product feature.

#### Short-term (configuration / usage)

| Approach | Notes |
|----------|--------|
| **Increase `top_k_results`** | More context per query; helps but bounded by LLM context window and latency |
| **Section-by-section prompting** | Ask separately: “Slides for KL Series”, “Slides for IMPETUS”, then combine |
| **Name sections explicitly** | “Use the Product Portfolio section including KL Series and IMPETUS” |
| **Select only the master file** in document picker | Avoids noise from other uploads |
| **Lower temperature** for factual generation | Reduces invented content (default is 0.7 in `llm.py`) |

Environment override example: `ASKNEXA_TOP_K_RESULTS=16` (if exposed via settings).

#### Medium-term (product improvements)

1. **Section-aware chunking** — split on DOCX headings (`Heading 1`, `Heading 2`) and store `section_title` in Chroma metadata.
2. **Two-phase “broad content” mode** for presentation / brochure / website:
   - Phase 1: extract or infer document outline (TOC or heading list)
   - Phase 2: retrieve chunks **per section**, then synthesize
3. **Diverse retrieval (MMR)** — ensure top-K spans different parts of the doc, not 8 similar “company overview” chunks.
4. **Hybrid search** — combine semantic search + keyword match for product names (`KL`, `IMPETUS`).
5. **“Single-document synthesis” mode** — when one large doc is selected, retrieve more chunks or use map-reduce (summarize per section → final deck).
6. **Re-ranking** — boost chunks whose headings/metadata match requested topics.
7. **Grounded generation rules** — for decks/brochures: mandatory citations, explicit ban on invented case studies.

---

### 5. Why did it create a case study slide with no source material?

This is a **grounding / hallucination** issue, not retrieval alone.

Current RAG instructions (`RAG_SYSTEM_PROMPT`) say to use excerpts only, but:

- The model is also asked to **“create a 10-slide presentation”** — a creative task.
- Small models (`llama3.2:3b`, etc.) often follow **generic presentation patterns** (Overview → Services → **Case Study** → Contact).
- **Temperature 0.7** allows plausible but unsupported content.
- There is **no hard rule** such as: *“Do not add case studies, examples, or client stories unless explicitly present in excerpts.”*
- Marketing templates similarly ask for structured marketing copy without strict anti-hallucination guardrails.

The model can **fill gaps** with standard marketing content even when the source doc has no case study.

---

## Recommended usage today (workarounds)

Until retrieval and generation are enhanced for large master files:

1. **Don’t ask for the full deck in one shot.** Use one query per major section (Overview, Product Portfolio, Services, etc.).
2. **Name products explicitly** in each query:  
   *“Create 2 slides for KL Series: technical specs, applications, differentiators — only from the master content file.”*
3. **Confirm the master file is the only selected document** in chat (document picker).
4. **Ask for source grounding:**  
   *“List which document sections you used. Do not add case studies or examples not in the source.”*
5. **For follow-ups**, repeat the product/section name rather than vague references like “tell me more about that.”
6. **Check chunk count** after upload (Documents tab). A very large file with 512-char chunks means 8 retrieved chunks is a small fraction.

---

## Suggested implementation priority (future)

When ready to improve the product for master-content / presentation use cases:

| Priority | Improvement | Addresses |
|----------|-------------|-----------|
| 1 | Stricter grounded-generation prompts (no invented case studies/examples) + lower temperature for RAG | Hallucinated slides |
| 2 | Higher or dynamic `top_k` for synthesis-style queries | Missing sections |
| 3 | Section-aware chunking + per-section retrieval | Product Portfolio gaps |
| 4 | Two-phase outline → per-section retrieval for “create presentation/brochure/website” | Broad content requests |
| 5 | Hybrid / keyword retrieval for product names | KL Series, IMPETUS, etc. |
| 6 | Accumulate or re-retrieve chunks across multi-turn synthesis sessions | Follow-up failures |

---

## Related files

| File | Role |
|------|------|
| `backend/app/config.py` | `chunk_size`, `chunk_overlap`, `top_k_results` |
| `backend/app/services/chunker.py` | Text splitting |
| `backend/app/services/document_processor.py` | PDF/DOCX text extraction |
| `backend/app/services/vector_store.py` | ChromaDB indexing and `search_similar()` |
| `backend/app/services/rag_service.py` | RAG prompts, history, context building |
| `backend/app/services/llm.py` | Ollama generation, temperature |
| `backend/app/services/marketing_templates.py` | Brochure, website, flyer templates |
| `DEVELOPER.md` | RAG pipeline overview and customization notes |

---

## Test scenario (reproduction reference)

**Input:** Company master content file with sections including:

- Company overview
- Engineering support
- Production facility
- Services
- **Product portfolio** (KL Series, IMPETUS Series, technical details, applications, key differentiators)

**Request:** “Create a 10-slide company presentation using all important information from the document.”

**Observed:**

- Slides covered overview, engineering, production, services
- **Product portfolio section missing**
- Follow-up questions about products returned “could not find specific product details”
- **Case study slide invented** despite no case study content in source

**Expected after improvements:** Full section coverage, grounded product slides, no fabricated case studies unless present in source.
