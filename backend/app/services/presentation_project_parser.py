from __future__ import annotations

"""Parse and validate presentation deck blocks embedded in AskNexa chat responses."""

import json
import re
from dataclasses import dataclass

from app.config import get_settings
from app.core.presentations import sanitize_output_filename

settings = get_settings()

PRESENTATION_FENCE_LANG = "asknexa-presentation"
_PRESENTATION_BLOCK_RE = re.compile(
    rf"```{re.escape(PRESENTATION_FENCE_LANG)}\s*\n([\s\S]*?)\n```",
    re.IGNORECASE,
)
_JSON_FENCE_RE = re.compile(r"```(?:json|asknexa-presentation)?\s*\n([\s\S]*?)\n```", re.IGNORECASE)
_LOOSE_JSON_OBJECT_RE = re.compile(r"\{[\s\S]*\"slides\"[\s\S]*\}")


@dataclass
class PresentationLimits:
    max_slides: int
    max_title_chars: int
    max_body_chars: int
    max_narrator_chars: int

    @classmethod
    def from_settings(cls, *, max_slides: int | None = None) -> PresentationLimits:
        return cls(
            max_slides=max_slides or settings.presentation_default_max_slides,
            max_title_chars=settings.presentation_max_title_chars,
            max_body_chars=settings.presentation_max_body_chars,
            max_narrator_chars=settings.tts_max_chars,
        )


@dataclass
class PresentationSlideDraft:
    title: str
    body: str
    narrator_text: str


@dataclass
class PresentationChatStorage:
    """Separate chat display text and presentation export JSON for history."""

    display_content: str
    export_json: str | None = None


@dataclass
class PresentationProjectDraft:
    project_name: str
    output_filename: str
    slides: list[PresentationSlideDraft]


def _content_looks_like_presentation_json(text: str) -> bool:
    stripped = (text or "").strip()
    if not stripped:
        return False
    if _PRESENTATION_BLOCK_RE.search(stripped) or _JSON_FENCE_RE.search(stripped):
        return True
    if stripped.startswith("{") and '"slides"' in stripped:
        return True
    return bool(_LOOSE_JSON_OBJECT_RE.search(stripped))


def extract_presentation_data(content: str) -> dict | None:
    """Return presentation JSON object from fenced or loose LLM output."""
    if not content:
        return None

    match = _PRESENTATION_BLOCK_RE.search(content)
    if match:
        try:
            data = json.loads(match.group(1).strip())
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

    for fence_match in _JSON_FENCE_RE.finditer(content):
        try:
            data = json.loads(fence_match.group(1).strip())
            if isinstance(data, dict) and isinstance(data.get("slides"), list):
                return data
        except json.JSONDecodeError:
            continue

    stripped = content.strip()
    if stripped.startswith("{"):
        try:
            data = json.loads(stripped)
            if isinstance(data, dict) and isinstance(data.get("slides"), list):
                return data
        except json.JSONDecodeError:
            pass

    loose_match = _LOOSE_JSON_OBJECT_RE.search(content)
    if loose_match:
        try:
            data = json.loads(loose_match.group(0))
            if isinstance(data, dict) and isinstance(data.get("slides"), list):
                return data
        except json.JSONDecodeError:
            pass

    return None


def extract_presentation_json(content: str) -> dict | None:
    """Return parsed JSON from an asknexa-presentation fenced block, if present."""
    return extract_presentation_data(content)


def parse_presentation_from_dict(
    data: dict,
    limits: PresentationLimits | None = None,
) -> PresentationProjectDraft | None:
    limits = limits or PresentationLimits.from_settings()
    if not isinstance(data, dict):
        return None

    slides_raw = data.get("slides")
    if not isinstance(slides_raw, list) or not slides_raw:
        return None
    if len(slides_raw) > limits.max_slides:
        return None

    slides: list[PresentationSlideDraft] = []
    for slide in slides_raw:
        if not isinstance(slide, dict):
            return None
        title = str(slide.get("title", "")).strip()
        body = str(slide.get("body", "")).replace("\r\n", "\n").replace("\r", "\n").strip()
        narrator_text = str(slide.get("narrator_text", "")).strip()
        if not title and not body:
            return None
        if len(title) > limits.max_title_chars:
            return None
        if len(body) > limits.max_body_chars:
            return None
        if len(narrator_text) > limits.max_narrator_chars:
            return None
        slides.append(
            PresentationSlideDraft(title=title, body=body, narrator_text=narrator_text)
        )

    project_name = str(data.get("project_name", "")).strip() or "Chat export"
    output_filename = sanitize_output_filename(
        str(data.get("output_filename", "") or project_name),
        default="presentation.pptx",
    )
    return PresentationProjectDraft(
        project_name=project_name,
        output_filename=output_filename,
        slides=slides,
    )


def parse_presentation_from_chat(
    content: str,
    limits: PresentationLimits | None = None,
) -> PresentationProjectDraft | None:
    """Return a validated presentation draft or None when content is not exportable."""
    data = extract_presentation_data(content)
    if not data:
        return None
    return parse_presentation_from_dict(data, limits)


def is_presentation_exportable(content: str, limits: PresentationLimits | None = None) -> bool:
    """Return True when chat content can be exported as a presentation project."""
    return parse_presentation_from_chat(content, limits) is not None


def strip_presentation_export_block(content: str) -> str:
    """Remove hidden presentation export JSON from text shown in chat."""
    if not content:
        return ""
    cleaned = _PRESENTATION_BLOCK_RE.sub("", content)
    cleaned = _JSON_FENCE_RE.sub("", cleaned)
    if _content_looks_like_presentation_json(cleaned):
        loose_match = _LOOSE_JSON_OBJECT_RE.search(cleaned)
        if loose_match:
            cleaned = cleaned.replace(loose_match.group(0), "")
    return cleaned.strip()


def draft_to_export_dict(draft: PresentationProjectDraft) -> dict:
    return {
        "project_name": draft.project_name,
        "output_filename": draft.output_filename,
        "slides": [
            {
                "title": slide.title,
                "body": slide.body,
                "narrator_text": slide.narrator_text,
            }
            for slide in draft.slides
        ],
    }


def presentation_draft_to_markdown(draft: PresentationProjectDraft) -> str:
    """Render a presentation draft as readable text for the chat UI."""
    lines = [
        f"## {draft.project_name}",
        "",
        f"**Output file:** `{draft.output_filename}`",
        "",
    ]
    for index, slide in enumerate(draft.slides, start=1):
        lines.append(f"### Slide {index}")
        lines.append("")
        lines.append(f"**Title:** {slide.title or f'Slide {index}'}")
        if slide.body:
            lines.append("")
            lines.append("**Slide main text:**")
            lines.append(slide.body)
        if slide.narrator_text:
            lines.append("")
            lines.append("**Narration text:**")
            lines.append(slide.narrator_text)
        lines.append("")
    return "\n".join(lines).strip()


def embed_presentation_export_block(draft: PresentationProjectDraft) -> str:
    """Embed export JSON in a fenced block (legacy combined-message format)."""
    payload = draft_to_export_dict(draft)
    return f"```{PRESENTATION_FENCE_LANG}\n{json.dumps(payload, indent=2)}\n```"


def normalize_presentation_message_storage(
    content: str,
    presentation_export: str | None = None,
    limits: PresentationLimits | None = None,
) -> PresentationChatStorage:
    """Ensure chat history stores readable text plus separate export JSON."""
    limits = limits or PresentationLimits.from_settings()
    export_json = (presentation_export or "").strip() or None
    draft: PresentationProjectDraft | None = None

    if export_json:
        draft = parse_presentation_from_export_json(export_json, limits)

    if not draft:
        draft = parse_presentation_from_chat(content, limits)
        if draft:
            export_json = json.dumps(draft_to_export_dict(draft))

    if draft:
        return PresentationChatStorage(
            display_content=presentation_draft_to_markdown(draft),
            export_json=export_json,
        )

    display = strip_presentation_export_block(content)
    return PresentationChatStorage(
        display_content=display or (content or "").strip(),
        export_json=None,
    )


def finalize_presentation_chat_storage(
    raw_llm_output: str,
    limits: PresentationLimits | None = None,
) -> PresentationChatStorage:
    """Split LLM output into display markdown and export JSON for chat history."""
    return normalize_presentation_message_storage(raw_llm_output, None, limits)


def split_stored_presentation_message(
    content: str,
    presentation_export: str | None,
    limits: PresentationLimits | None = None,
) -> PresentationChatStorage:
    """Normalize stored chat rows (new split columns or legacy combined content)."""
    return normalize_presentation_message_storage(content, presentation_export, limits)


def parse_presentation_from_export_json(
    export_json: str,
    limits: PresentationLimits | None = None,
) -> PresentationProjectDraft | None:
    """Parse a stored presentation_export JSON column."""
    if not export_json:
        return None
    try:
        data = json.loads(export_json)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    return parse_presentation_from_dict(data, limits)


def parse_presentation_from_stored_message(
    content: str,
    presentation_export: str | None = None,
    limits: PresentationLimits | None = None,
) -> PresentationProjectDraft | None:
    """Parse export payload from DB columns or legacy embedded block."""
    storage = normalize_presentation_message_storage(content, presentation_export, limits)
    if not storage.export_json:
        return None
    return parse_presentation_from_export_json(storage.export_json, limits)


def is_presentation_exportable_message(
    content: str,
    presentation_export: str | None = None,
    limits: PresentationLimits | None = None,
) -> bool:
    return parse_presentation_from_stored_message(content, presentation_export, limits) is not None


def finalize_presentation_chat_content(
    raw_llm_output: str,
    limits: PresentationLimits | None = None,
) -> str:
    """Legacy helper: combined display + hidden export block in one string."""
    storage = finalize_presentation_chat_storage(raw_llm_output, limits)
    if storage.export_json:
        draft = parse_presentation_from_export_json(storage.export_json, limits)
        if draft:
            return f"{storage.display_content}\n\n{embed_presentation_export_block(draft)}"
    return storage.display_content
