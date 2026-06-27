# How AskNexa Works

**A plain-language guide to what AskNexa does and how its features fit together.**

This document is for anyone who needs to **understand the product** — project owners, operators, trainers, or new team members. It explains concepts and behaviour, not source code.

**Version:** 1.2.0

---

## Table of Contents

1. [What is AskNexa?](#what-is-asknexa)
2. [The big picture](#the-big-picture)
3. [Who sees what — user privacy](#who-sees-what--user-privacy)
4. [Documents — upload and indexing](#documents--upload-and-indexing)
5. [Chat — asking questions about your files](#chat--asking-questions-about-your-files)
6. [Long-form content in chat](#long-form-content-in-chat)
7. [Text to Audio](#text-to-audio)
8. [Presentation Builder](#presentation-builder)
9. [Admin and settings](#admin-and-settings)
10. [What runs on the server](#what-runs-on-the-server)
11. [Where your data is stored](#where-your-data-is-stored)
12. [What AskNexa does not do](#what-asknexa-does-not-do)
13. [Feature summary table](#feature-summary-table)

---

## What is AskNexa?

**AskNexa** is an **offline AI assistant** that runs on your organisation’s own Linux server. After setup, it **does not need the internet** to work.

You can:

- **Upload** business documents (PDF, Word, Excel, text, and similar formats)
- **Chat** with an AI that answers using **your** documents as reference
- **Generate speech** from any text you type
- **Build PowerPoint presentations** with optional spoken narration on each slide

Everything stays on your server. Your documents are not sent to public cloud AI services.

```mermaid
flowchart LR
    subgraph Users
        U1[User A]
        U2[User B]
        AD[Admin]
    end

    subgraph Server["Your AskNexa server (offline)"]
        UI[Web interface]
        APP[AskNexa application]
        DOCS[(Your documents)]
        AI[Local AI models]
        VOICE[Speech engine]
    end

    U1 --> UI
    U2 --> UI
    AD --> UI
    UI --> APP
    APP --> DOCS
    APP --> AI
    APP --> VOICE
```

**In one sentence:** AskNexa reads your files, remembers them in a searchable form, and uses a local AI to answer questions and create content — without calling the public internet.

---

## The big picture

AskNexa has **four main areas** in the web interface:

| Area | Purpose |
|------|---------|
| **Chat** | Talk to the AI; optionally use uploaded documents for answers |
| **Documents** | Upload and manage files that Chat can use |
| **Text to Audio** | Turn typed text into a downloadable speech file |
| **Presentations** | Build a slide deck (.pptx) with optional narration per slide |

```mermaid
mindmap
  root((AskNexa))
    Chat
      New conversations
      Past sessions
      Document-backed answers
      Long-form drafts
    Documents
      Upload files
      Automatic indexing
      Per-user library
    Text to Audio
      Type any text
      Choose voice and speed
      Download WAV
    Presentations
      Optional template
      Add slides
      Optional narration
      Download PPTX
    Settings
      Change password
      Admin controls
```

**Settings** (gear icon) is where users change passwords; admins also manage users, AI model choice, and presentation limits.

---

## Who sees what — user privacy

Each person logs in with their **own username and password**. AskNexa keeps workspaces **separate**:

- Your **chat history** is only yours
- Your **uploaded documents** are only yours
- When the AI searches documents, it **only searches yours**

Two users on the same server never see each other’s files or conversations.

```mermaid
flowchart TB
    subgraph UserA["User A's workspace"]
        A1[Chat sessions A]
        A2[Documents A]
        A3[Search index A]
    end

    subgraph UserB["User B's workspace"]
        B1[Chat sessions B]
        B2[Documents B]
        B3[Search index B]
    end

    SERVER[Same AskNexa server]

    SERVER --> UserA
    SERVER --> UserB

    A1 -.->|hidden from B| B1
    A2 -.->|hidden from B| B2
```

**Admin** users can create accounts and check system health, but they **do not** automatically see other users’ documents or chats.

**First login:** new accounts must change their temporary password before using the app.

---

## Documents — upload and indexing

### What happens when you upload a file?

Uploading is **not** the same as simply storing a file on disk. AskNexa **prepares** the file so the AI can search it quickly later.

```mermaid
flowchart TD
    A[You upload a PDF, Word file, etc.] --> B[Text is extracted from the file]
    B --> C[Text is split into small sections called chunks]
    C --> D[Each chunk is converted to a searchable fingerprint]
    D --> E[Chunks are stored in a search index]
    E --> F[Status shows indexed successfully]

    style F fill:#d1fae5
```

**Think of it like this:** instead of re-reading a 100-page manual every time you ask a question, AskNexa pre-reads it once, bookmarks the important parts, and jumps to the right bookmarks when you ask something.

### Supported file types

| Type | Examples |
|------|----------|
| PDF | Reports, manuals |
| Word | `.docx` |
| Plain text | `.txt` |
| Spreadsheets | `.xlsx`, `.csv` |

### Section-aware indexing (smarter bookmarks)

For structured documents (especially Word files with headings), AskNexa also recognises **sections** — like “Product Portfolio” or “Pricing”. That helps when you ask for content that spans a whole chapter, not just one paragraph.

### Re-index

If the system is upgraded with better indexing, you can **re-index** an existing file without uploading it again. That refreshes the bookmarks using the latest method.

---

## Chat — asking questions about your files

### Basic chat flow

1. You type a question
2. Optionally turn on **“Use uploaded documents”** and pick which files to include
3. AskNexa finds the most relevant passages from those files
4. A **local AI model** (via Ollama) writes an answer based on those passages
5. The answer appears in your chat session

```mermaid
sequenceDiagram
    participant You
    participant AskNexa
    participant Index as Document index
    participant AI as Local AI (Ollama)

    You->>AskNexa: Ask a question
    AskNexa->>Index: Find relevant passages
    Index-->>AskNexa: Top matching chunks
    AskNexa->>AI: Question + passages
    AI-->>AskNexa: Draft answer
    AskNexa-->>You: Reply in chat
```

### Chat sessions

Conversations are saved as **sessions** in the sidebar. You can:

- Start a **new chat** anytime
- **Return** to an old session and continue where you left off

Each session remembers the recent back-and-forth so follow-up questions make sense (for example, “Tell me more about that”).

### Document picker

When document mode is on, you choose **which** uploaded files the AI may use — not necessarily every file you have ever uploaded. That keeps answers focused.

### Progress messages

Long operations (especially big questions or content generation) show **plain-English status** while you wait, such as:

- “Reading your question…”
- “Reading: Product Portfolio”
- “Writing your answer…”

You are not shown internal technical logs.

### Optional chat toggles

| Toggle | What it does |
|--------|----------------|
| **Use uploaded documents** | Answers can use your indexed files |
| **Add suggested content** | AI may add helpful ideas **not** copied from your documents (clearly marked) |
| **Show sources** | Grounded answers can show which document passages were used |

**Important:** “Suggested content” is still generated by the **local AI** on your server — it is **not** fetched from the internet.

---

## Long-form content in chat

When you ask for something **large and structured** — for example, “Create a 10-slide presentation outline from this brochure” — AskNexa switches to a **deeper writing process**:

```mermaid
flowchart LR
    Q[Your request] --> M[Map document sections]
    M --> H[Harvest facts from each section]
    H --> V[Verify facts against source text]
    V --> C[Compose final content]
    C --> O[Optional enhancement layer]
    O --> R[Response to you]
```

**In plain terms:**

1. **Map** — figure out which parts of your document matter
2. **Harvest** — pull out factual statements section by section
3. **Verify** — drop claims that cannot be matched to the source
4. **Compose** — write the final answer in a readable structure
5. **Enhance** (optional) — add suggestions if you allowed that toggle

This is **chat output** (text in the conversation). It is separate from the **Presentation Builder**, which creates an actual `.pptx` file.

---

## Text to Audio

**Text to Audio** is independent of chat and documents.

```mermaid
flowchart LR
    T[You type text] --> V[Choose voice and speed]
    V --> P[Piper speech engine on server]
    P --> W[WAV audio file]
    W --> D[Preview or download]
```

| Step | What you do |
|------|-------------|
| 1 | Open **Text to Audio** in the sidebar |
| 2 | Paste or type text (up to the configured limit) |
| 3 | Choose accent (American / British), voice (male / female), and speed |
| 4 | Click **Generate Audio** |
| 5 | Listen in the browser or **download** the WAV file |

**Voice engine:** Piper runs entirely on your server. No cloud text-to-speech service is used.

**Requires:** Piper program and voice model files installed on the server (included in the offline bundle).

---

## Presentation Builder

The **Presentation Builder** creates a real **PowerPoint file** (`.pptx`) — not just text in chat.

```mermaid
flowchart TD
    subgraph Prepare
        TPL[Optional: upload template .pptx]
        BLK[Or: use black slide theme]
    end

    subgraph Build
        S1[Slide 1: title + text + optional narrator script]
        S2[Slide 2: ...]
        SN[Slide N: ...]
        OR[Reorder slides]
    end

    subgraph Generate
        TXT[Place text on slides]
        TTS[Create speech for narrator scripts]
        EMB[Embed audio on slides]
        OUT[Download presentation.pptx]
    end

    TPL --> Build
    BLK --> Build
    S1 --> OR
    S2 --> OR
    SN --> OR
    OR --> TXT
    TXT --> TTS
    TTS --> EMB
    EMB --> OUT
```

### Slide content

For each slide you provide:

| Field | Required? | Purpose |
|-------|-----------|---------|
| **Title** | Title or body needed | Shown at top of slide |
| **Slide text** | Title or body needed | Bullet points (one line = one bullet) |
| **Narrator text** | Optional | Spoken audio for that slide only |

AskNexa controls **font sizes** for title and bullets — you provide the words, not fancy formatting.

### Templates

- **With template:** upload a `.pptx` that has a standard “Title and Content” layout. Your branding (logo, colours) usually lives on the slide master.
- **Without template:** AskNexa uses a simple **black background** with white text.

### Narration

If you add **narrator text** on a slide:

1. Piper creates a WAV file for that script
2. The audio is **embedded** on the slide
3. In **Microsoft PowerPoint (desktop)**, a **speaker icon** appears at the bottom-right
4. In **Slide Show**, you **click the icon** to play (audio does not auto-start by default)

**Narration uses the same Piper engine as Text to Audio.**

### Viewing presentations

| Where you open the file | Narration |
|-------------------------|-----------|
| **Microsoft PowerPoint (desktop)** | Works — recommended |
| **Google Drive / Google Slides** | Usually **does not** show or play embedded audio |
| **LibreOffice** | Limited support |

Always **download** the file from AskNexa and open it in PowerPoint for narration.

### Save your work (export / import project)

Projects are **saved on your computer**, not on the server:

1. Enter a **Project name** and **Output file name** (e.g. `Board-Update.pptx`)
2. Click **Export project** → downloads `My-Deck.asknexa-project.json`
3. Later, click **Import project** and select that file
4. Edit slides and click **Generate Presentation** again

Custom templates under 8 MB are included inside the project file. Larger templates are saved separately — re-upload after import.

See **[Presentation Projects](docs/PRESENTATION-PROJECTS.md)** for details.

### Workflow tips

1. Fill in slide details → click **Add slide**
2. Repeat for all slides
3. Use **↑ / ↓** to reorder before generating
4. Confirm slide list shows **“With narration”** where expected
5. Set **Output file name** if you want something other than `presentation.pptx`
6. Click **Generate Presentation** and download
7. **Export project** to keep a copy of all slide text for next time

---

## Admin and settings

### Every user

- **Change password** in Settings
- Log out when finished (especially on shared machines)

### Admin only

| Capability | Purpose |
|------------|---------|
| **Add users** | Create accounts for colleagues |
| **Reset passwords** | Help users who are locked out |
| **Choose LLM model** | Pick which local Ollama model powers chat |
| **Max slides per presentation** | Limit deck size (default 30) |
| **System health** | See if Ollama, speech engine, and indexing look OK |

Admins see **more detailed error messages** when something fails. Regular users see simple success/failure messages.

```mermaid
flowchart TB
    subgraph Roles
        USER[Regular user]
        ADMIN[Admin user]
    end

    USER --> UC[Chat, Documents, TTS, Presentations]
    USER --> US[Change own password]

    ADMIN --> UC
    ADMIN --> US
    ADMIN --> UM[Manage users]
    ADMIN --> ML[Select AI model]
    ADMIN --> HL[View system health]
    ADMIN --> PL[Presentation limits]
```

---

## What runs on the server

AskNexa combines several **local** components. None of them require internet after installation.

```mermaid
flowchart TB
    subgraph Browser
        WEB[Web browser]
    end

    subgraph AskNexaServer["AskNexa server"]
        APP[AskNexa web application]
        DB[(SQLite database)]
        CHROMA[(Search index)]
        FILES[(Uploaded files)]
    end

    subgraph LocalAI["Local AI services"]
        OLLAMA[Ollama — language model for chat]
        EMBED[Embedding model — document search]
        PIPER[Piper — text to speech]
    end

    WEB <-->|HTTPS/HTTP| APP
    APP --> DB
    APP --> CHROMA
    APP --> FILES
    APP --> OLLAMA
    APP --> EMBED
    APP --> PIPER
```

| Component | Role in plain English |
|-----------|------------------------|
| **AskNexa application** | The main program users interact with via the browser |
| **SQLite database** | Stores users, chat sessions, and document records |
| **Search index (ChromaDB)** | Stores the “fingerprints” of document chunks for fast lookup |
| **Embedding model** | Turns text into searchable fingerprints (CPU-friendly) |
| **Ollama** | Runs the language model that writes chat answers |
| **Piper** | Turns text into speech for Text to Audio and presentation narration |

**CPU only:** AskNexa is designed for servers **without a GPU**. Models are chosen to be small enough for CPU inference.

**Multiple instances:** an organisation can run more than one copy (for example production on port 8080 and a test copy on 8081). Each copy has its own data and users; they can share heavy model files to save disk space.

---

## Where your data is stored

Everything lives under the AskNexa install folder on the server (for example `/opt/AskNexa`):

```mermaid
flowchart LR
    subgraph DataFolder["data/ folder"]
        DB[asknexa.db — users and chats]
        UP[uploads/user_X — raw files]
        CH[chroma — search fingerprints]
        TTS[tts — temporary audio jobs]
        PRES[presentations — templates and PPTX jobs]
    end

    subgraph ModelsFolder["models/ folder"]
        EM[embeddings]
        OL[ollama models via Ollama]
        PI[piper + voice files]
    end
```

| Data | What it is |
|------|------------|
| **Database** | User accounts, chat history metadata, document list |
| **Uploads** | Original files you uploaded |
| **Search index** | Processed chunks for RAG (not human-readable) |
| **TTS jobs** | Temporary speech files (expire after about a day) |
| **Presentation jobs** | Generated decks and debug WAV files (expire after about a day) |

Back up the **`data/`** folder if you need to preserve users, chats, and indexes.

---

## What AskNexa does not do

Understanding limits avoids wrong expectations:

| AskNexa does **not** | Explanation |
|----------------------|-------------|
| Browse the internet | All AI runs locally; no live web search |
| Replace Microsoft PowerPoint editing | Presentation Builder creates decks; fine layout editing is done in PowerPoint |
| Auto-play narration in Slide Show | You click the speaker icon to play (by design) |
| Show embedded audio in Google Slides reliably | Use PowerPoint desktop for narration |
| Share documents between users by default | Each user has a private library |
| Guarantee 100% factual chat answers | AI can still misphrase; use sources toggle and verify critical facts |
| Require a GPU | Built for CPU servers |

---

## Feature summary table

| Feature | Input | Output | Needs documents? | Needs Ollama? | Needs Piper? |
|---------|-------|--------|------------------|---------------|--------------|
| **Document upload** | PDF, DOCX, etc. | Searchable index | — | No | No |
| **Chat (Q&A)** | Question + optional docs | Text answer | Optional | Yes | No |
| **Chat (long-form)** | Big request + docs | Structured text | Usually yes | Yes | No |
| **Text to Audio** | Typed text | WAV file | No | No | Yes |
| **Presentation Builder** | Slides + optional template | PPTX file | No | No | Only if narration |
| **Admin** | Settings | Users, limits, health | No | For health check | For health check |

---

## Related documentation

| Document | Audience | Content |
|----------|----------|---------|
| [README.md](../README.md) | Operators & users | Installation and quick usage |
| [DEVELOPER.md](../DEVELOPER.md) | Developers | Code structure, API, troubleshooting |
| [CHANGELOG.md](../CHANGELOG.md) | Everyone | Version history |

---

## Glossary

| Term | Simple meaning |
|------|----------------|
| **RAG** | Retrieval-Augmented Generation — the AI looks up relevant parts of your documents before answering |
| **Chunk** | A small piece of text cut from a longer document for searching |
| **Embedding** | A numeric fingerprint that represents text meaning for search |
| **Ollama** | Software that runs large language models locally |
| **Piper** | Offline text-to-speech engine |
| **LLM** | Large Language Model — the AI that writes text responses |
| **Template** | A `.pptx` file whose design AskNexa fills with your slide content |
| **Session** | One saved chat conversation |

---

*This guide describes AskNexa v1.2.0. For technical changes between versions, see [CHANGELOG.md](../CHANGELOG.md).*
