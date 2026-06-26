from __future__ import annotations

"""AskNexa presentation template validation and default black theme."""

from dataclasses import dataclass
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.util import Inches, Pt

from app.config import get_settings

settings = get_settings()


class PresentationError(Exception):
    """Raised when presentation building fails with a user-safe message."""


@dataclass(frozen=True)
class TemplateValidationResult:
    valid: bool
    message: str
    layout_name: str | None = None


def validate_template_file(path: Path, *, max_mb: int | None = None) -> TemplateValidationResult:
    """Validate an uploaded PowerPoint template for AskNexa."""
    limit_mb = max_mb or settings.presentation_max_template_mb
    if not path.is_file():
        return TemplateValidationResult(False, "Please upload a PowerPoint file (.pptx).")

    if path.suffix.lower() != ".pptx":
        return TemplateValidationResult(False, "Only PowerPoint files (.pptx) are supported.")

    size_mb = path.stat().st_size / (1024 * 1024)
    if size_mb > limit_mb:
        return TemplateValidationResult(
            False,
            f"This file is too large. Please use a template under {limit_mb} MB.",
        )

    try:
        presentation = Presentation(str(path))
    except Exception:
        return TemplateValidationResult(
            False,
            "This file doesn't appear to be a valid PowerPoint presentation.",
        )

    layout = find_title_content_layout(presentation)
    if layout is None:
        return TemplateValidationResult(
            False,
            "Your template needs at least one slide layout with a title and content area.",
        )

    return TemplateValidationResult(
        True,
        "Your template looks good and is ready to use.",
        layout_name=layout.name,
    )


def find_title_content_layout(presentation: Presentation):
    """Return the first slide layout that has title and body placeholders."""
    for layout in presentation.slide_layouts:
        has_title = False
        has_body = False
        for placeholder in layout.placeholders:
            placeholder_type = placeholder.placeholder_format.type
            if placeholder_type == PP_PLACEHOLDER.TITLE:
                has_title = True
            if placeholder_type in (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT):
                has_body = True
        if has_title and has_body:
            return layout
    return None


def clear_slides(presentation: Presentation) -> None:
    """Remove all slides while keeping slide masters from the template."""
    slide_ids = list(presentation.slides._sldIdLst)
    for slide_id in slide_ids:
        relation_id = slide_id.rId
        presentation.part.drop_rel(relation_id)
        presentation.slides._sldIdLst.remove(slide_id)


def create_black_presentation() -> Presentation:
    """Build an in-memory presentation with a black slide design."""
    presentation = Presentation()
    layout = find_title_content_layout(presentation)
    if layout is None and presentation.slide_layouts:
        layout = presentation.slide_layouts[0]
    if layout is None:
        raise PresentationError("Could not prepare the default slide design.")

    sample = presentation.slides.add_slide(layout)
    set_black_background(sample)
    apply_slide_text(sample, "Sample", "", dark_theme=True)
    clear_slides(presentation)
    return presentation


def set_black_background(slide) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = RGBColor(0, 0, 0)


def apply_slide_text(slide, title: str, body: str, *, dark_theme: bool) -> None:
    """Apply app-managed title and bullet text to slide placeholders."""
    title_size = Pt(settings.presentation_title_font_pt)
    body_size = Pt(settings.presentation_body_font_pt)
    title_text = title.strip()
    body_lines = [line.strip() for line in body.replace("\r\n", "\n").split("\n") if line.strip()]

    for shape in slide.placeholders:
        placeholder_type = shape.placeholder_format.type
        if placeholder_type == PP_PLACEHOLDER.TITLE and title_text:
            text_frame = shape.text_frame
            text_frame.clear()
            paragraph = text_frame.paragraphs[0]
            paragraph.text = title_text
            paragraph.font.size = title_size
            paragraph.font.bold = True
            if dark_theme:
                paragraph.font.color.rgb = RGBColor(255, 255, 255)
        elif placeholder_type in (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT) and body_lines:
            text_frame = shape.text_frame
            text_frame.clear()
            for index, line in enumerate(body_lines):
                paragraph = text_frame.paragraphs[0] if index == 0 else text_frame.add_paragraph()
                paragraph.text = line
                paragraph.level = 0
                paragraph.font.size = body_size
                if dark_theme:
                    paragraph.font.color.rgb = RGBColor(230, 230, 230)


def _bring_shape_to_front(shape) -> None:
    """Place a shape above template backgrounds and footer graphics."""
    element = shape._element
    parent = element.getparent()
    if parent is not None:
        parent.remove(element)
        parent.append(element)


def embed_slide_audio(slide, audio_path: Path) -> None:
    """Attach generated narration audio to a slide (visible speaker icon, top layer)."""
    presentation = slide.part.package.presentation_part.presentation
    icon_size = Inches(1.0)
    margin = Inches(0.25)
    left = presentation.slide_width - icon_size - margin
    top = presentation.slide_height - icon_size - margin

    shape = slide.shapes.add_movie(
        str(audio_path),
        left,
        top,
        icon_size,
        icon_size,
        mime_type="audio/wav",
    )
    _bring_shape_to_front(shape)
