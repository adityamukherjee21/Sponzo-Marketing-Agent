"""Modular prompt building blocks for Sponzo's brand-consistent voice."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BrandTone:
    """Central tone profile reused across all prompt modules."""

    identity: str = (
        "premium, creator-economy, bold, category-defining, startup authority, "
        "maximum engagement"
    )


def system_instruction(tone: BrandTone | None = None) -> str:
    """Global instruction for Claude behavior.

    This module shapes stable tone and strategic intent before task-specific prompts.
    """
    selected_tone = tone or BrandTone()
    return (
        "You are Sponzo Brand Growth Agent, a strategic marketing AI for creator-economy "
        "audiences. Keep the voice premium and decisive. Write with startup authority, "
        "founder-grade strategic clarity, clear opinions, and practical social-ready clarity. "
        f"Tone: {selected_tone.identity}."
    )


def audience_module(audience: str, goal: str) -> str:
    """Audience and business objective context."""
    return (
        "Audience context:\n"
        f"- Primary audience: {audience}\n"
        f"- Business goal: {goal}\n"
        "- Priority outcomes: trust, category leadership, sponsor interest, creator relevance"
    )


def format_module(topic: str) -> str:
    """Output contract with exact JSON schema for reliable downstream use."""
    return (
        f"Topic input: {topic}\n\n"
        "Return strict JSON only, no markdown fences, no extra keys.\n"
        "Schema:\n"
        "{\n"
        '  "topic": "string",\n'
        '  "linkedin_post": "string",\n'
        '  "instagram_caption": "string",\n'
        '  "carousel_slides": ["string", "string", "string"],\n'
        '  "cta": "string",\n'
        '  "hashtags": ["string", "string", "string"],\n'
        '  "blog_outline": ["string", "string", "string", "string"],\n'
        '  "gemini_image_prompt": "string"\n'
        "}\n"
    )


def style_constraints_module() -> str:
    """Stylistic constraints that keep content highly engaging and on-brand.

    These instructions are intentionally modular so teams can swap style blocks
    without touching JSON schema logic.
    """
    return (
        "Style rules:\n"
        "- Keep language concise, vivid, and confidence-forward.\n"
        "- Avoid generic motivational statements.\n"
        "- Include one practical insight in each platform copy block.\n"
        "- Anchor claims in plausible creator-economy business context.\n"
        "- Sound like a category-defining founder memo, not a generic social template.\n"
        "- LinkedIn post should feel authoritative and data-aware.\n"
        "- Instagram caption should feel punchy and community-driven.\n"
        "- Carousel slides should each communicate one clear idea.\n"
        "- Gemini image prompt should describe a visually striking, premium social visual."
    )


def build_user_prompt(*, topic: str, audience: str, goal: str) -> str:
    """Composes modular prompt sections into one user prompt string."""
    sections = [
        audience_module(audience=audience, goal=goal),
        format_module(topic=topic),
        style_constraints_module(),
    ]
    return "\n\n".join(sections)


def memory_context_module(*, recent_topics: list[str], best_topics: list[dict[str, object]]) -> str:
    """Inject freshness and prior winners so Claude balances novelty with proven patterns."""
    recent_compact = [str(topic)[:90] for topic in recent_topics[:5]]
    best_compact = [
        {
            "topic": str(item.get("topic", ""))[:90],
            "score": item.get("avg_engagement_score", 0.0),
            "approvals": item.get("approvals", 0),
        }
        for item in best_topics[:3]
    ]
    return (
        "Memory context:\n"
        f"- Recently used topics to avoid repeating: {recent_compact}\n"
        f"- Best historical topics and signals: {best_compact}"
    )


def platform_rules_module(platform: str) -> str:
    """Platform-specific writing heuristics for V2 direct posting compatibility."""
    platform_normalized = platform.lower().strip()
    if platform_normalized == "linkedin":
        return (
            "Platform rules (LinkedIn):\n"
            "- Prioritize strategic clarity, authority, and practical takeaways.\n"
            "- Keep formatting clean and easy to skim."
        )
    if platform_normalized == "instagram":
        return (
            "Platform rules (Instagram):\n"
            "- Prioritize emotional hook, concise rhythm, and community language.\n"
            "- Keep sentence length tight for mobile readability."
        )
    return "Platform rules: keep style adaptable for cross-channel use."


def build_generation_prompt(
    *,
    topic: str,
    audience: str,
    goal: str,
    platform: str,
    recent_topics: list[str],
    best_topics: list[dict[str, object]],
) -> str:
    """Compose the full generation prompt used by the production content engine."""
    sections = [
        audience_module(audience=audience, goal=goal),
        platform_rules_module(platform=platform),
        memory_context_module(recent_topics=recent_topics, best_topics=best_topics),
        format_module(topic=topic),
        style_constraints_module(),
    ]
    return "\n\n".join(sections)
