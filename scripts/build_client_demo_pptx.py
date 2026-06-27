#!/usr/bin/env python3
"""Generate AskNexa client demo presentation (.pptx)."""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

OUTPUT = Path(__file__).resolve().parent.parent / "docs" / "AskNexa-Client-Demo.pptx"

# Brand colours
NAVY = RGBColor(15, 23, 42)
ACCENT = RGBColor(37, 99, 235)
WHITE = RGBColor(255, 255, 255)
MUTED = RGBColor(100, 116, 139)
LIGHT_BG = RGBColor(248, 250, 252)
GREEN = RGBColor(22, 101, 52)
AMBER = RGBColor(146, 64, 14)


def set_slide_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_textbox(
    slide,
    left,
    top,
    width,
    height,
    text: str,
    *,
    font_size: int = 18,
    bold: bool = False,
    color: RGBColor = NAVY,
    align=PP_ALIGN.LEFT,
) -> None:
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    p = tf.paragraphs[0]
    p.text = text
    p.alignment = align
    p.font.size = Pt(font_size)
    p.font.bold = bold
    p.font.color.rgb = color


def add_bullets(
    slide,
    left,
    top,
    width,
    height,
    lines: list[str],
    *,
    font_size: int = 16,
    color: RGBColor = NAVY,
    level0_size: int | None = None,
) -> None:
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.level = 0
        p.font.size = Pt(level0_size or font_size)
        p.font.color.rgb = color
        p.space_after = Pt(6)


def slide_header(slide, title: str, subtitle: str = "") -> None:
    set_slide_bg(slide, LIGHT_BG)
    add_textbox(slide, Inches(0.6), Inches(0.35), Inches(9), Inches(0.7), title, font_size=32, bold=True, color=NAVY)
    if subtitle:
        add_textbox(slide, Inches(0.6), Inches(1.05), Inches(9), Inches(0.5), subtitle, font_size=14, color=MUTED)
    # accent bar
    bar = slide.shapes.add_shape(1, Inches(0.6), Inches(0.25), Inches(1.2), Inches(0.06))
    bar.fill.solid()
    bar.fill.fore_color.rgb = ACCENT
    bar.line.fill.background()


def title_slide(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    set_slide_bg(slide, NAVY)
    add_textbox(
        slide,
        Inches(0.8),
        Inches(2.2),
        Inches(8.5),
        Inches(1.2),
        "AskNexa",
        font_size=48,
        bold=True,
        color=WHITE,
        align=PP_ALIGN.LEFT,
    )
    add_textbox(
        slide,
        Inches(0.8),
        Inches(3.3),
        Inches(8.5),
        Inches(0.8),
        "Offline AI Document Assistant\nfor Your Internal Network",
        font_size=24,
        color=RGBColor(191, 219, 254),
    )
    add_textbox(
        slide,
        Inches(0.8),
        Inches(5.8),
        Inches(8),
        Inches(0.5),
        "Client overview  •  v1.2.0  •  CPU-only, no GPU required",
        font_size=14,
        color=MUTED,
    )


def build() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(10)
    prs.slide_height = Inches(7.5)

    title_slide(prs)

    # 2 Use case
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide_header(slide, "The Use Case", "Why organisations deploy AskNexa on their internal network")
    add_bullets(
        slide,
        Inches(0.7),
        Inches(1.6),
        Inches(8.6),
        Inches(5.2),
        [
            "Teams need AI answers grounded in internal documents — policies, product specs, proposals, training material",
            "Regulated or security-sensitive environments cannot send documents to public cloud AI services",
            "Knowledge is scattered across PDFs, Word files, spreadsheets, and reports — hard to search manually",
            "Marketing and enablement teams need drafts (posts, brochures, presentations) without exposing source files externally",
            "AskNexa runs entirely inside your network: upload once, chat privately, optional speech and slide output",
        ],
        font_size=17,
    )

    # 3 What is AskNexa
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide_header(slide, "What Is AskNexa?", "One platform, four capabilities — all offline after installation")
    add_bullets(
        slide,
        Inches(0.7),
        Inches(1.6),
        Inches(4.2),
        Inches(5),
        [
            "📄 Documents — upload & index files",
            "💬 Chat — AI Q&A using your documents",
            "🔊 Text to Audio — offline speech (Piper)",
            "📊 Presentations — build .pptx with optional narration",
            "",
            "Web browser access — no app install for users",
            "Per-user private workspaces",
            "Admin-managed accounts & models",
        ],
        font_size=16,
    )
    add_textbox(
        slide,
        Inches(5.2),
        Inches(1.7),
        Inches(4.2),
        Inches(4.8),
        "Your data stays on YOUR server\n\n"
        "• No internet required at runtime\n"
        "• No documents sent to OpenAI / Google / etc.\n"
        "• Local language model (Ollama)\n"
        "• Local search index (embeddings)\n"
        "• Optional local text-to-speech",
        font_size=15,
        color=NAVY,
    )
    box = slide.shapes.add_shape(1, Inches(5.0), Inches(1.55), Inches(4.5), Inches(5.0))
    box.fill.solid()
    box.fill.fore_color.rgb = RGBColor(239, 246, 255)
    box.line.color.rgb = ACCENT

    # 4 Features detail
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide_header(slide, "Feature Overview")
    features = [
        ("Document intelligence", "PDF, DOCX, TXT, XLSX, CSV • Section-aware indexing • Re-index without re-upload"),
        ("RAG chat", "Pick which documents to use • Saved sessions • Source citations option • Long-form synthesis"),
        ("Text to Audio", "US/UK voices • Speed control • Download WAV • Independent of chat"),
        ("Presentation Builder", "Custom template or black theme • Per-slide narration • Reorder slides • Download .pptx"),
        ("Admin & security", "User roles • Forced password change • Model selection • Per-user data isolation"),
    ]
    y = 1.55
    for title, desc in features:
        add_textbox(slide, Inches(0.7), Inches(y), Inches(2.4), Inches(0.35), title, font_size=15, bold=True, color=ACCENT)
        add_textbox(slide, Inches(3.1), Inches(y), Inches(6.2), Inches(0.55), desc, font_size=14, color=NAVY)
        y += 0.95

    # 5 How it works
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide_header(slide, "How It Works", "Simple mental model for stakeholders")
    steps = [
        "1.  Upload documents  →  text extracted and indexed for search",
        "2.  Ask a question in Chat  →  relevant passages retrieved from YOUR files",
        "3.  Local AI (Ollama) writes an answer  →  shown in browser, saved in session",
        "4.  Optional: generate speech or a PowerPoint deck from your content",
    ]
    add_bullets(slide, Inches(0.8), Inches(1.7), Inches(8.5), Inches(3.5), steps, font_size=18)
    add_textbox(
        slide,
        Inches(0.8),
        Inches(5.0),
        Inches(8.5),
        Inches(1.5),
        "Think of AskNexa as: pre-read your manuals once, bookmark the important parts, "
        "then answer questions by jumping to the right bookmarks — without sending files to the cloud.",
        font_size=15,
        color=MUTED,
    )

    # 6 vs Notebook LM
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide_header(slide, "AskNexa vs Google Notebook LM", "Honest comparison for internal deployment decisions")
    rows = [
        ("Deployment", "Your Linux server, air-gapped OK", "Google cloud — internet required"),
        ("Data residency", "100% on your infrastructure", "Processed on Google servers"),
        ("User isolation", "Built-in per-user workspaces", "Google account / workspace model"),
        ("Offline operation", "Yes, after initial install", "No"),
        ("Document formats", "PDF, DOCX, TXT, XLSX, CSV", "PDF, Google Docs, pasted text, URLs"),
        ("Speech output", "Built-in (Piper, offline)", "Notebook LM audio overview (cloud)"),
        ("Slide export", "Native .pptx builder + narration", "Slides export (cloud ecosystem)"),
        ("Model choice", "Admin picks Ollama model", "Google-controlled models"),
        ("GPU required", "No — CPU optimised", "N/A (cloud hosted)"),
        ("Setup effort", "IT installs once on server", "Low — sign in with Google"),
    ]
    y = 1.45
    add_textbox(slide, Inches(0.6), Inches(y), Inches(2.5), Inches(0.3), "Topic", font_size=12, bold=True, color=WHITE)
    add_textbox(slide, Inches(3.2), Inches(y), Inches(3.2), Inches(0.3), "AskNexa", font_size=12, bold=True, color=WHITE)
    add_textbox(slide, Inches(6.5), Inches(y), Inches(3.2), Inches(0.3), "Notebook LM", font_size=12, bold=True, color=WHITE)
    hdr = slide.shapes.add_shape(1, Inches(0.55), Inches(y - 0.05), Inches(9.0), Inches(0.38))
    hdr.fill.solid()
    hdr.fill.fore_color.rgb = NAVY
    hdr.line.fill.background()
    y += 0.42
    for i, (topic, ask, nb) in enumerate(rows):
        bg = LIGHT_BG if i % 2 == 0 else WHITE
        row_shape = slide.shapes.add_shape(1, Inches(0.55), Inches(y - 0.02), Inches(9.0), Inches(0.42))
        row_shape.fill.solid()
        row_shape.fill.fore_color.rgb = bg
        row_shape.line.fill.background()
        add_textbox(slide, Inches(0.65), Inches(y), Inches(2.4), Inches(0.38), topic, font_size=11, bold=True, color=NAVY)
        add_textbox(slide, Inches(3.2), Inches(y), Inches(3.1), Inches(0.38), ask, font_size=11, color=GREEN)
        add_textbox(slide, Inches(6.5), Inches(y), Inches(3.1), Inches(0.38), nb, font_size=11, color=MUTED)
        y += 0.44

    # 7 Benefits
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide_header(slide, "Benefits for Internal Deployment")
    add_bullets(
        slide,
        Inches(0.7),
        Inches(1.6),
        Inches(8.6),
        Inches(5.3),
        [
            "Compliance-friendly — sensitive PDFs and contracts never leave your network",
            "Predictable cost — no per-token cloud billing; standard Linux server hardware",
            "Multi-user ready — each employee gets a private document library and chat history",
            "No GPU capex — runs on CPU-only servers common in enterprise data centres",
            "Air-gap capable — full offline bundle for disconnected environments",
            "Extensible — open deployment on your terms; optional second instance for UAT/dev",
            "Unified toolkit — Q&A, marketing drafts, audio, and slides in one internal portal",
        ],
        font_size=17,
    )

    # 8 Limitations
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide_header(slide, "Limitations & Expectations", "Set the right expectations with stakeholders")
    add_bullets(
        slide,
        Inches(0.7),
        Inches(1.55),
        Inches(8.6),
        Inches(5.4),
        [
            "Smaller local models (≈3B parameters) — less fluent than largest cloud models; verify critical facts",
            "No live internet search — answers come from uploaded documents + local AI, not the web",
            "CPU inference — complex requests take longer than cloud GPU services; progress shown in UI",
            "English-first TTS — Piper voices US/GB English; presentation narration needs PowerPoint desktop",
            "Not a full PowerPoint editor — Presentation Builder fills templates; polish in PowerPoint",
            "Google Slides / Drive — embedded narration in exported decks may not play (use PowerPoint)",
            "IT setup required — Linux server, Ollama, offline bundle install (one-time effort)",
            "RAG quality depends on document structure — very poor scans or messy PDFs index less well",
        ],
        font_size=15,
    )

    # 9 HW vs limits — key slide
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide_header(slide, "Hardware Requirements vs Feature Limits", "Planning guide for infrastructure teams")

    # Left column - HW
    add_textbox(slide, Inches(0.6), Inches(1.45), Inches(4.3), Inches(0.4), "Recommended hardware", font_size=16, bold=True, color=ACCENT)
    hw_lines = [
        "OS: Linux (Ubuntu/Debian), 64-bit",
        "CPU: 4+ cores (8+ for heavier concurrent use)",
        "RAM: 16 GB minimum (32 GB recommended)",
        "Disk: 30–50 GB free (models + documents)",
        "GPU: Not required",
        "Network: Internal LAN; internet only for initial install",
        "Browser: Any modern browser for users",
        "Optional: second server instance for UAT (different port)",
    ]
    add_bullets(slide, Inches(0.6), Inches(1.9), Inches(4.3), Inches(4.8), hw_lines, font_size=13)

    # Right column - limits
    add_textbox(slide, Inches(5.1), Inches(1.45), Inches(4.3), Inches(0.4), "Default feature limits", font_size=16, bold=True, color=ACCENT)
    limit_lines = [
        "LLM: Ollama ~2–3 GB per model (e.g. llama3.2:3b)",
        "Chat TTS text: 3,000 characters per request",
        "Presentation slides: 30 per deck (admin up to 200)",
        "Slide title: 200 chars; body: 4,000 chars",
        "Template upload: 25 MB max .pptx",
        "Documents: PDF, DOCX, TXT, XLSX, CSV",
        "Concurrent users: depends on CPU/RAM (no hard cap)",
        "Session timeout: 8 hours (configurable)",
    ]
    add_bullets(slide, Inches(5.1), Inches(1.9), Inches(4.3), Inches(4.8), limit_lines, font_size=13)

    divider = slide.shapes.add_shape(1, Inches(4.95), Inches(1.4), Inches(0.03), Inches(5.5))
    divider.fill.solid()
    divider.fill.fore_color.rgb = RGBColor(203, 213, 225)
    divider.line.fill.background()

    add_textbox(
        slide,
        Inches(0.6),
        Inches(6.55),
        Inches(8.8),
        Inches(0.6),
        "Rule of thumb: if the server comfortably runs Ollama + 16 GB RAM, all features are available. "
        "Heavy document libraries and many simultaneous chat users benefit from 32 GB RAM and 8 CPU cores.",
        font_size=11,
        color=MUTED,
    )

    # 10 Deployment
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide_header(slide, "Deployment Overview", "Typical rollout on internal network")
    add_bullets(
        slide,
        Inches(0.7),
        Inches(1.6),
        Inches(8.6),
        Inches(4.8),
        [
            "1. Prepare Linux server (or VM) on internal network",
            "2. Install AskNexa offline bundle + Ollama + embedding & voice models",
            "3. Access via http://<internal-ip>:8080 — no public internet exposure required",
            "4. Admin creates user accounts; users change passwords on first login",
            "5. Users upload documents → chat → optional audio / presentations",
            "6. Backup data/ folder for documents, indexes, and user database",
        ],
        font_size=17,
    )

    # 11 Next steps
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, NAVY)
    add_textbox(slide, Inches(0.8), Inches(2.0), Inches(8.5), Inches(0.9), "Next Steps", font_size=40, bold=True, color=WHITE)
    add_bullets(
        slide,
        Inches(0.9),
        Inches(3.1),
        Inches(8.2),
        Inches(3.5),
        [
            "Live demo on your internal network (pilot VM)",
            "POC with sample documents from your organisation",
            "Review security, backup, and user provisioning with IT",
            "Questions & discussion",
        ],
        font_size=20,
        color=RGBColor(226, 232, 240),
    )
    add_textbox(
        slide,
        Inches(0.8),
        Inches(6.2),
        Inches(8),
        Inches(0.5),
        "AskNexa v1.2.0  •  Offline • Secure • CPU-only",
        font_size=14,
        color=MUTED,
        align=PP_ALIGN.CENTER,
    )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(OUTPUT))
    return OUTPUT


if __name__ == "__main__":
    path = build()
    print(f"Created: {path} ({path.stat().st_size // 1024} KB)")
