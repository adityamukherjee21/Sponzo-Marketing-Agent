"""Content generation engine for multi-format Sponzo marketing assets."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from agents.prompt_system import build_generation_prompt, system_instruction
from integrations import OllamaClient


class SponzoContentOutput(BaseModel):
    """Validated content package contract used by downstream systems."""

    topic: str
    linkedin_post: str
    instagram_caption: str
    carousel_slides: list[str] = Field(min_length=3)
    cta: str
    hashtags: list[str] = Field(min_length=3)
    blog_outline: list[str] = Field(min_length=4)
    gemini_image_prompt: str


class ContentAgent:
    """High-level content engine for Ollama-powered social strategy generation."""

    def __init__(self, client: OllamaClient, logger: logging.Logger | None = None) -> None:
        self.client = client
        self.logger = logger or logging.getLogger("sponzo_growth_agent.content_agent")

    def generate_content_package(
        self,
        *,
        topic: str,
        platform: str,
        audience: str,
        goal: str,
        recent_topics: list[str] | None = None,
        best_topics: list[dict[str, object]] | None = None,
    ) -> SponzoContentOutput:
        """Generate and validate a complete multi-channel content package."""
        user_prompt = build_generation_prompt(
            topic=topic,
            audience=audience,
            goal=goal,
            platform=platform,
            recent_topics=recent_topics or [],
            best_topics=best_topics or [],
        )
        system_prompt = system_instruction()

        try:
            raw_payload = self.client.generate_json(
                prompt=user_prompt,
                system_prompt=system_prompt,
            )
            return SponzoContentOutput.model_validate(raw_payload)
        except ValidationError as exc:
            self.logger.error("Claude JSON schema validation failed: %s", exc)
            return self._fallback_output(topic=topic, platform=platform)
        except Exception as exc:
            self.logger.exception("Content generation failed: %s", exc)
            return self._fallback_output(topic=topic, platform=platform)

    @staticmethod
    def to_dict(output: SponzoContentOutput) -> dict[str, Any]:
        """Helper for serializing validated content into JSON-friendly dict."""
        return output.model_dump()

    def _fallback_output(self, *, topic: str, platform: str) -> SponzoContentOutput:
        """Safe local fallback when Claude is unavailable or returns invalid JSON."""
        platform_label = platform.lower().strip()
        linkedin_post = (
            f"{topic}: In creator partnerships, trust compounds faster than ad spend. "
            "Sponzo helps sponsors and creators move from one-off deals to repeatable outcomes. "
            "What proof would increase your confidence before signing the next campaign?"
        )
        instagram_caption = (
            f"{topic} in one line: trust scales sponsorships.\n"
            "Creators want clarity. Sponsors want outcomes. Sponzo connects both sides with confidence.\n"
            "Drop your biggest partnership blocker below."
        )

        if platform_label == "instagram":
            linkedin_post, instagram_caption = instagram_caption, linkedin_post

        return SponzoContentOutput(
            topic=topic,
            linkedin_post=linkedin_post,
            instagram_caption=instagram_caption,
            carousel_slides=[
                "Slide 1: Why trust is the highest-leverage growth asset in creator partnerships",
                "Slide 2: The 3 alignment signals creators and sponsors should validate early",
                "Slide 3: How Sponzo reduces friction from outreach to campaign execution",
            ],
            cta="Comment your current creator-sponsor growth bottleneck.",
            hashtags=["#CreatorEconomy", "#BrandPartnerships", "#Sponzo"],
            blog_outline=[
                "Problem: Why creator-sponsor partnerships stall before execution",
                "Insight: Trust and clarity outperform short-term negotiation wins",
                "Framework: A simple decision checklist for both creators and sponsors",
                "Action: How to test and scale your next partnership with Sponzo",
            ],
            gemini_image_prompt=(
                f"{topic}; luxury black startup branding, creator economy, "
                "Sponzo premium UI feel, dark cinematic typography"
            ),
        )
