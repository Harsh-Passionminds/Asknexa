# Presentation Projects — Export / Import

**AskNexa v1.2.1+**

Presentation **projects are stored on the user's computer**, not on the AskNexa server. Users **export** a project file to save their work and **import** it later to edit text and regenerate a `.pptx`.

---

## Why client-side storage?

| Server-side projects | Client-side export/import |
|----------------------|---------------------------|
| Data stays on server disk | User owns the file (USB, SharePoint, email to self) |
| Backup is IT responsibility | User controls retention and sharing |
| Multi-server sync needed | Move between machines by copying one file |
| Fits air-gapped policy for *drafts* | Draft content never persisted server-side |

The server still:

- Validates templates and generates `.pptx` on demand
- Holds **temporary** uploaded templates and **ephemeral** generation jobs (~24h TTL)
- Does **not** store project names, slide text, or exported project JSON

---

## User workflow

```mermaid
flowchart LR
    A[Build slides in browser] --> B[Export project]
    B --> C[".asknexa-project.json on PC"]
    C --> D[Later: Import project]
    D --> E[Edit slides / filename]
    E --> F[Generate presentation]
    F --> G[Download .pptx]
```

**From chat (v1.4+):** Ask for a slide deck with documents selected. When the assistant reply includes an `asknexa-presentation` block, **Export deck** on that message downloads the same project file format. Import it under **Presentations** → **Import project**.

1. Open **Presentations** → add slides, voice, optional template  
2. Enter **Project name** and **Output file name**  
3. **Export project** → saves `My-Deck.asknexa-project.json` to Downloads  
4. Later: **Import project** → pick that file → edit → **Generate**  
5. Download uses the **Output file name** you set (e.g. `Q3-Review.pptx`)

---

## Project file format

**Extension:** `.asknexa-project.json`  
**Format id:** `asknexa-presentation-project`  
**Version:** `1`

| Field | Description |
|-------|-------------|
| `project_name` | Display name (e.g. "Q3 Sales Review") |
| `output_filename` | Desired `.pptx` download name |
| `template_mode` | `black` or `custom` |
| `template_original_name` | Original `.pptx` filename if custom |
| `template_embedded` | `true` if template bytes included |
| `template_base64` | Optional embedded template (≤ 8 MB) |
| `voice` | `accent`, `gender`, `speed`, `voice_id` |
| `slides` | Array of `title`, `body`, `narrator_text` |
| `exported_at` | ISO timestamp |

### Template handling

| Case | Export | Import |
|------|--------|--------|
| Black theme | `template_mode: black` | No upload needed |
| Custom template ≤ 8 MB | Embedded as base64 in JSON | Restored and re-uploaded to server for generation |
| Custom template > 8 MB | Slides exported; user warned to keep `.pptx` separately | User must **re-upload** template before Generate |

Templates on the server remain **session-scoped** (for generation only), not a project library.

---

## Output file name

- User sets **Output file name** in the UI (defaults from project name)  
- Server sanitizes: no paths, safe characters, `.pptx` extension  
- Download uses this name via `Content-Disposition`

---

## API (generation only)

Projects do not use new CRUD endpoints. Existing APIs:

| Endpoint | Role |
|----------|------|
| `POST /presentations/generate` | Accepts `output_filename` + slide payload |
| `GET /presentations/{job_id}/download` | Returns file with stored filename |
| `GET /presentations/templates/{id}/download` | Export helper — download template for embedding (same user, ephemeral) |
| `POST /presentations/templates/upload` | Required again after import if template not embedded |

---

## Limits

| Limit | Value |
|-------|--------|
| Template embed in project file | 8 MB |
| Template upload (server) | 25 MB (config) |
| Slides per deck | Admin setting (default 30) |
| Output filename | 128 chars (sanitized) |

---

## Security & privacy

- Project JSON may contain **confidential slide text** — treat like any document on the user's PC  
- Embedded templates are base64 inside the same JSON  
- Import/export runs entirely in the **browser**; project file is not uploaded to the server unless user clicks **Generate** (slides sent for `.pptx` build only)  
- Logout clears in-browser editor state; **exported file** is unaffected

---

## Future enhancements (not implemented)

- Project file encryption/password  
- Version history inside JSON  
- Separate `.asknexa-project.zip` (JSON + template) without size embed  
- React UI parity  

---

## Related docs

- [HOW-ASKNEXA-WORKS.md](HOW-ASKNEXA-WORKS.md) — Presentation Builder overview  
- [DEVELOPER.md](../DEVELOPER.md) — API and troubleshooting  
