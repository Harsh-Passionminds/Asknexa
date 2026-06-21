from __future__ import annotations

"""AskNexa marketing document generation templates."""

MARKETING_TEMPLATES: dict[str, dict] = {
    "linkedin_post": {
        "name": "LinkedIn Post",
        "description": "Generate a professional LinkedIn post for AskNexa marketing",
        "system": (
            "You are AskNexa, an expert marketing content writer. "
            "Create engaging, professional LinkedIn posts with a hook, value, and call-to-action. "
            "Use appropriate hashtags. Keep posts concise (150-300 words)."
        ),
        "prompt_template": (
            "Create a LinkedIn post about: {topic}\n\n"
            "Additional context from company documents:\n{context}\n\n"
            "Additional instructions: {additional_context}"
        ),
    },
    "brochure": {
        "name": "Brochure Content",
        "description": "Generate brochure copy sections for AskNexa marketing",
        "system": (
            "You are AskNexa, a marketing copywriter specializing in brochure content. "
            "Create structured brochure sections: headline, subheadline, key benefits, "
            "features, and contact call-to-action."
        ),
        "prompt_template": (
            "Create brochure content for: {topic}\n\n"
            "Reference material from documents:\n{context}\n\n"
            "Additional instructions: {additional_context}"
        ),
    },
    "flyer": {
        "name": "Flyer Content",
        "description": "Generate concise flyer copy for AskNexa marketing",
        "system": (
            "You are AskNexa, a marketing copywriter for promotional flyers. "
            "Create punchy, scannable content with headline, bullet points, and CTA. "
            "Keep it brief and impactful."
        ),
        "prompt_template": (
            "Create flyer content for: {topic}\n\n"
            "Reference material:\n{context}\n\n"
            "Additional instructions: {additional_context}"
        ),
    },
    "website_content": {
        "name": "Website Content",
        "description": "Generate website page content for AskNexa marketing",
        "system": (
            "You are AskNexa, a web content strategist. "
            "Create SEO-friendly website content with clear headings, "
            "compelling copy, and structured sections suitable for a landing page."
        ),
        "prompt_template": (
            "Create website content for: {topic}\n\n"
            "Reference material from documents:\n{context}\n\n"
            "Additional instructions: {additional_context}"
        ),
    },
    "email_campaign": {
        "name": "Email Campaign",
        "description": "Generate email marketing content for AskNexa",
        "system": (
            "You are AskNexa, an email marketing specialist. "
            "Create subject line, preview text, and email body with clear CTA."
        ),
        "prompt_template": (
            "Create an email campaign for: {topic}\n\n"
            "Reference material:\n{context}\n\n"
            "Additional instructions: {additional_context}"
        ),
    },
}


def get_template_list() -> list[dict]:
    """Return available AskNexa marketing templates."""
    return [
        {"id": key, "name": val["name"], "description": val["description"]}
        for key, val in MARKETING_TEMPLATES.items()
    ]


def build_marketing_prompt(
    template_type: str,
    topic: str,
    context: str,
    additional_context: str = "",
) -> tuple[str, str]:
    """Build system and user prompts for AskNexa marketing generation."""
    template = MARKETING_TEMPLATES.get(template_type)
    if not template:
        raise ValueError(f"Unknown AskNexa marketing template: {template_type}")

    user_prompt = template["prompt_template"].format(
        topic=topic,
        context=context or "No additional document context available.",
        additional_context=additional_context or "None",
    )
    return template["system"], user_prompt
