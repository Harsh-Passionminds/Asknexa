# AskNexa Output Enhancement Proposal

**Date:** June 2026  
**Status:** Implemented (June 2026)  
**Related:** [RAG-CONTENT-GENERATION-ANALYSIS.md](./RAG-CONTENT-GENERATION-ANALYSIS.md)

---

## 1. Design goal

Improve AskNexa for **content generation from uploaded documents** (presentations, brochures, website pages) with this quality bar:

| Content type | Requirement |
|--------------|-------------|
| **Document-sourced content** | Must be **100% correct** — every fact, spec, product name, and claim must match the uploaded file |
| **Extra / creative content** | **Allowed** — e.g. case study slides, vision statements, generic CTAs, transitional copy — as long as it is **clearly separated** from document facts and not presented as sourced from the file |

**Non-goal:** Blocking all content that is not in the source. A case study slide is fine if labeled as illustrative/suggested, not if it invents a client story and presents it as company fact.

---

## 2. Core idea: two-layer output model

Split every generation task into two explicit layers instead of one mixed prompt → one mixed answer.

```
┌─────────────────────────────────────────────────────────┐
│  LAYER A — GROUNDED (from documents)                    │
│  Facts extracted per section, with source references    │
│  Must pass verification against retrieved chunks        │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│  LAYER B — ENHANCEMENT (optional, creative)             │
│  Suggested slides, examples, narrative glue             │
│  Clearly marked: "Suggested — not from source document" │
└─────────────────────────────────────────────────────────┘
```

**User-facing rule:** Anything that looks like a **fact** (product specs, capabilities, locations, certifications, client names, numbers) must come from Layer A only. Layer B can add structure and polish, not substitute facts.

---

## 3. Why the current pipeline falls short

Today AskNexa does **one retrieval + one generation** in a single step:

- Only **8 chunks** reach the model per query
- No **section map** of the master file
- No **fact extraction** step before writing slides
- No **separation** between sourced facts and creative filler
- **Same temperature (0.7)** for factual extraction and creative writing

Result: correct sections get partial coverage; missing sections get guessed; invented case studies read like real company facts.

---

## 4. Proposed architecture (high level)

```
UPLOAD (preprocessing — runs once per document)
    │
    ├─ Extract text + structure (headings, lists, tables)
    ├─ Build section tree (TOC)
    ├─ Chunk by section (not only by 512 chars)
    ├─ Index in Chroma with rich metadata
    └─ Optional: keyword index for product names (KL Series, IMPETUS, …)

GENERATION REQUEST (e.g. "10-slide company presentation")
    │
    ├─ Phase 1 — DOCUMENT MAP
    │     List major sections from selected document(s)
    │     User sees outline before full generation (optional confirm)
    │
    ├─ Phase 2 — FACT HARVEST (per section)
    │     Retrieve all relevant chunks per section (not global top-8)
    │     LLM extracts bullet facts ONLY — no prose, no creativity
    │     Each fact tagged: section, source chunk id, verbatim quote
    │
    ├─ Phase 3 — COMPOSE OUTPUT
    │     Build slides/pages from harvested facts (Layer A)
    │     Optionally add enhancement slides (Layer B)
    │
    └─ Phase 4 — VERIFY (lightweight)
          Cross-check Layer A claims against source quotes
          Flag or remove unsupported factual statements
```

This replaces "hope top-8 chunks cover everything" with **systematic section coverage**.

---

## 5. Preprocessing enhancements (upload time)

You indicated preprocessing improvements are acceptable. Recommended changes at ingest:

### 5.1 Structure-aware extraction

**Current:** DOCX/PDF → flat text → 512-char chunks.  
**Proposed:**

| Source | Capture |
|--------|---------|
| DOCX | Heading levels (H1/H2/H3), paragraph style, bullet lists |
| PDF | Page numbers, detected headings where possible |
| All | Section title per chunk, `chunk_index` within section |

Store in Chroma metadata: `section_title`, `heading_level`, `page_number` (if available), `document_id`, `chunk_index`.

### 5.2 Section-first chunking

- Split on **section boundaries** first (heading → heading)
- Within long sections, sub-chunk with overlap (e.g. 800–1200 chars with 128 overlap — tunable)
- Never split mid-sentence where avoidable
- Keep product blocks (name + specs + applications) together when possible

### 5.3 Document outline (TOC) cache

After ingest, store a **section index** per document in SQLite:

```json
{
  "document_id": 12,
  "sections": [
    { "title": "Company Overview", "chunk_ids": ["...", "..."] },
    { "title": "Product Portfolio", "chunk_ids": ["...", "..."] },
    { "title": "KL Series", "parent": "Product Portfolio", "chunk_ids": ["..."] }
  ]
}
```

Used in Phase 1 (map) and Phase 2 (per-section retrieval) without re-parsing the file each chat.

### 5.4 Keyword / entity pass (optional, high value for product docs)

During ingest, extract and index:

- Product family names (KL Series, IMPETUS Series)
- Model numbers, certifications, standards
- Key differentiator phrases

Enables **hybrid retrieval**: semantic + keyword match so product names are not missed by embedding similarity alone.

**Effort:** Medium | **Impact:** High for master content / product catalogs

---

## 6. Retrieval enhancements (query time)

### 6.1 Task-aware retrieval modes

| Mode | When | Behavior |
|------|------|----------|
| **Q&A** (current) | Short questions | Top-K semantic search (K configurable) |
| **Synthesis** | Presentation, brochure, website | Section-by-section retrieval + higher K per section |
| **Product lookup** | Named series/model | Hybrid keyword + semantic |

Detect synthesis intent from keywords: *presentation, slides, brochure, website, all sections, complete overview*.

### 6.2 Per-section retrieval (synthesis mode)

For each section in the document map:

1. Retrieve top-N chunks **within that section only** (metadata filter `section_title`)
2. Use MMR (maximal marginal relevance) for diversity inside the section
3. Merge into a **section fact pack** — not a single global top-8

Example for a 10-section master file: 8 chunks × 10 sections = up to 80 chunks considered, but organized — not 8 chunks total.

### 6.3 Dynamic K and caps

| Parameter | Q&A | Synthesis |
|-----------|-----|-----------|
| Chunks per section | — | 6–12 |
| Max total chunks per job | 8 | 60–100 (with map-reduce to fit LLM context) |
| Temperature (extraction) | 0.1–0.2 | 0.1–0.2 |
| Temperature (composition) | 0.5–0.7 | 0.5–0.7 |

Large documents use **map-reduce**: summarize facts per section first, then compose final output from section summaries (all summaries must cite source chunk ids).

---

## 7. Generation pipeline (output enhancement)

### Phase 1 — Document map (outline)

**Input:** Selected document(s) + user request  
**Output:** Structured outline of major sections found in the file

Example:

```
1. Company Overview
2. Engineering Support
3. Production Facility
4. Services
5. Product Portfolio
   5.1 KL Series
   5.2 IMPETUS Series
6. Key Differentiators
```

**Optional UX:** Show outline to user — "Generate all sections" or "Select sections for this deck."

Ensures **Product Portfolio** is explicitly in the plan before any slide text is written.

---

### Phase 2 — Fact harvest (Layer A only)

**Prompt discipline:**

- Extract **only** statements explicitly supported by provided excerpts
- Output structured JSON or bullets, not marketing prose
- Required fields: `fact`, `section`, `source_id`, `quote_snippet`

Example output:

```json
{
  "section": "KL Series",
  "facts": [
    {
      "fact": "Operating temperature range -40°C to +85°C",
      "source_id": "doc_12_chunk_34",
      "quote": "...operating temperature -40°C to +85°C..."
    }
  ]
}
```

**Temperature:** 0.1–0.2  
**Rule:** If not in excerpts → omit (do not guess).

This phase is where **100% document accuracy** is enforced.

---

### Phase 3 — Compose output (Layer A + optional Layer B)

**Layer A slides/pages** — built only from Phase 2 facts:

- One or more slides per section from the map
- Product portfolio gets dedicated slides per series (KL, IMPETUS, …)
- Each slide footer or block: `Source: [Section name] — [filename]`

**Layer B enhancement (optional)** — user toggle: *"Add suggested slides (not from document)"*

| Allowed in Layer B | Not allowed in Layer B |
|--------------------|-------------------------|
| Generic case study template (clearly labeled fictional/illustrative) | Fake client names presented as real |
| Vision / "Why choose us" narrative glue | Product specs not in source |
| Thank you / contact / agenda slides | Competitor comparisons not in source |
| Transition copy between factual slides | Invented certifications or awards |

**Labeling examples:**

- Slide title suffix: `(Suggested — illustrative)`
- Separate appendix: **"Enhancement slides — not from source document"**
- Visual badge in UI: `Grounded` vs `Suggested`

---

### Phase 4 — Verification (fact check Layer A)

Lightweight automated check before returning output:

1. For each factual bullet in Layer A, verify `quote_snippet` appears in the indexed chunk (string / fuzzy match)
2. LLM second pass (low temperature): "List any statements in this output not directly supported by these excerpts"
3. Unsupported factual lines → remove, rewrite, or mark `⚠ Unverified — review`

**Note:** Layer B is excluded from verification — it is intentionally not sourced.

**Effort:** Medium | **Impact:** High trust for document-derived content

---

## 8. Output format recommendations

### 8.1 Presentation output structure

```markdown
# Company Presentation (10 slides)

## Grounded content (from: Master_Content_File.docx)

### Slide 1 — Company Overview
- [fact from doc]
- [fact from doc]
Source: Company Overview · Master_Content_File.docx

### Slide 5 — KL Series
- [spec from doc]
- [applications from doc]
Source: Product Portfolio / KL Series · Master_Content_File.docx

---

## Suggested enhancement slides (not from source document)

### Slide 9 — Illustrative Case Study
[Generic example scenario — not based on company documents]
```

### 8.2 Brochure / website

Same pattern:

- **Factual blocks** → Layer A, cited
- **Marketing wrapper** → Layer B, labeled

### 8.3 Chat UI affordances

| Feature | Purpose |
|---------|---------|
| Toggle: "Add suggested content" | Controls Layer B |
| Toggle: "Show sources" | Expand citations per paragraph |
| Section checklist before generate | User picks Product Portfolio, Services, etc. |
| "Coverage report" after generate | Lists which doc sections were used / skipped |

---

## 9. Prompt strategy summary

| Step | Temperature | Creativity | Accuracy requirement |
|------|-------------|------------|----------------------|
| Fact harvest | 0.1–0.2 | None | 100% — omit if not in source |
| Factual composition | 0.2–0.3 | Low — structure only | 100% — paraphrase allowed, no new facts |
| Enhancement layer | 0.6–0.8 | High | N/A — must be labeled non-source |
| Verification | 0.0–0.1 | None | Flag unsupported factual claims |

**Key instruction change:** Replace vague "answer only using excerpts" with:

> **Grounded content:** Every factual statement must be traceable to a provided excerpt. Paraphrasing is allowed; adding facts is not.  
> **Suggested content:** You may add illustrative slides and narrative glue only in the designated Suggested section, and never present them as facts from the document.

---

## 10. Phased implementation roadmap

### Phase A — Quick wins (low effort, noticeable improvement)

| Item | Description |
|------|-------------|
| Synthesis detection | Route "presentation/brochure/website" to a different pipeline |
| Higher K for synthesis | e.g. 20–30 chunks or per-section loop |
| Lower temp for RAG facts | 0.2 for document Q&A; keep 0.7 only for Layer B |
| Explicit output sections | Prompt asks for `## From document` vs `## Suggested` |
| User prompt hint | Document picker + "include all sections" checkbox |

**Timeline estimate:** 1–2 weeks  
**Risk:** Low

---

### Phase B — Preprocessing & section retrieval (medium effort, high impact)

| Item | Description |
|------|-------------|
| Section-aware DOCX chunking | Headings + metadata in Chroma |
| TOC cache in SQLite | Section index per document |
| Per-section retrieval | Fixes Product Portfolio misses |
| Hybrid keyword index | Product names (KL, IMPETUS) |

**Timeline estimate:** 2–4 weeks  
**Risk:** Medium — re-index existing documents after deploy

---

### Phase C — Full fact pipeline (higher effort, best accuracy)

| Item | Description |
|------|-------------|
| Map → harvest → compose → verify | Full 4-phase pipeline |
| Structured fact JSON intermediate | Auditable, reusable |
| Coverage report | Shows skipped sections |
| UI: outline confirm + source toggle | User control |

**Timeline estimate:** 4–6 weeks  
**Risk:** Medium — LLM context limits on very large files; may need map-reduce

---

### Phase D — Optional advanced

| Item | Description |
|------|-------------|
| Dedicated "Presentation" / "Brochure" mode in UI | First-class workflow, not free-form chat |
| Multi-pass verification with admin review queue | Enterprise quality gate |
| Re-ranking model | Better chunk selection offline |

---

## 11. Trade-offs and constraints (offline / CPU)

AskNexa runs **offline on CPU** with smaller models (e.g. `llama3.2:3b`). Implications:

| Constraint | Mitigation |
|------------|------------|
| Small LLM weak at long structured JSON | Shorter per-section calls instead of one huge job |
| Context window limits | Map-reduce per section; don't send 100 chunks at once |
| Slower multi-phase = longer wait | Progress UI per phase ("Mapping… Harvesting KL Series… Composing…") |
| Verification not perfect on 3B models | Combine LLM check + simple string match against chunks |

**Recommendation:** Phase B (section retrieval) delivers the biggest accuracy gain for product portfolio coverage even before full verification. Phase C verification is still worth it for the "100% correct" bar on Layer A.

---

## 12. Success criteria (how to evaluate after implementation)

Use the same master content file test:

| Test | Pass criteria |
|------|----------------|
| 10-slide presentation | Includes **Product Portfolio** with KL Series and IMPETUS details matching source |
| Fact accuracy | Spot-check 20 factual bullets — 20/20 match document (no wrong specs) |
| Extra case study slide | Allowed if in **Suggested** section, not mixed into factual slides |
| Follow-up "tell me more about IMPETUS" | Retrieves IMPETUS section chunks, not generic "not found" |
| Coverage report | Lists all major sections; flags any with zero chunks used |

---

## 13. Recommendation for review

**If you want maximum accuracy with acceptable extra content:**

1. **Adopt the two-layer model** (Grounded vs Suggested) — aligns with your stated preference  
2. **Implement Phase B first** — section-aware preprocessing + per-section retrieval (fixes missed Product Portfolio)  
3. **Add Phase A quick wins in parallel** — synthesis mode, lower extraction temperature, labeled output sections  
4. **Implement Phase C verification** for Layer A before calling document output "100% correct"  
5. **Keep Layer B optional** via UI toggle — default on or off per your marketing workflow preference  

**Suggested default:** Layer A always on; Layer B on by default but clearly labeled — user can disable for strictly factual decks.

---

## 14. Open decisions for you

Before implementation, please decide:

1. **Default for "Suggested content"** — on or off by default?  
2. **Outline confirmation** — show section map and wait for user approval, or auto-generate?  
3. **Re-index on deploy** — acceptable to require re-upload/re-index of existing documents after section chunking?  
4. **Presentation as chat vs dedicated mode** — new sidebar workflow or enhanced chat prompts?  
5. **Accuracy vs speed** — multi-phase pipeline adds 2–4× latency; acceptable for synthesis tasks only?

---

## 15. Related documents

- [RAG-CONTENT-GENERATION-ANALYSIS.md](./RAG-CONTENT-GENERATION-ANALYSIS.md) — Problem analysis  
- [DEVELOPER.md](../DEVELOPER.md) — Current RAG pipeline and config
