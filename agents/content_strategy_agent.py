"""Legacy strategy agent kept for backward compatibility.

Preferred path for new development is `ContentAgent` + `prompt_system`.
"""

from __future__ import annotations

import json
from textwrap import dedent

from integrations import OllamaClient


class ContentStrategyAgent:
    """Builds platform-specific social strategy and copy using local text models."""

    def __init__(self, client: OllamaClient) -> None:
        self.client = client

    def generate_strategy(
        self,
        *,
        topic: str,
        platform: str,
        audience: str,
        goal: str,
        top_topics: list[dict[str, object]],
        recent_topics: list[str] | None = None,
    ) -> dict[str, object]:
        prompt = self._build_prompt(
            topic=topic,
            platform=platform,
            audience=audience,
            goal=goal,
            top_topics=top_topics,
            recent_topics=recent_topics or [],
        )
        raw = self.client.generate_text(prompt)
        return self._safe_parse(raw)

    def _build_prompt(
        self,
        *,
        topic: str,
        platform: str,
        audience: str,
        goal: str,
        top_topics: list[dict[str, object]],
        recent_topics: list[str],
    ) -> str:
        return dedent(
            f"""
            You are the Sponzo Brand Growth Agent.
            Create strategic, high-engagement social content for {platform}.

            Inputs:
            - Topic: {topic}
            - Audience: {audience}
            - Goal: {goal}
            - Historical winning topics: {json.dumps(top_topics, ensure_ascii=False)}
            - Recently used topics to avoid repeating: {json.dumps(recent_topics, ensure_ascii=False)}

            Output strict JSON with this schema only:
            {{
              "positioning": "string",
              "content_pillar": "string",
              "hook_options": ["string", "string", "string"],
              "caption": "string",
              "cta": "string",
              "hashtags": ["string", "string", "string"],
                            "gemini_image_prompt": "string",
              "review_checklist": ["string", "string", "string"]
            }}

            Rules:
            - Caption must be platform-native.
            - LinkedIn: concise, credible, insight-first.
            - Instagram: punchy, emotionally resonant, creator-friendly.
            - Keep strategic continuity with winning topics, but do not repeat the same theme angles from recently used topics.
            - Do not include markdown code fences.
            """
        ).strip()

    def _safe_parse(self, raw: str) -> dict[str, object]:
        payload = self._extract_json(raw)
        fallback = {
            "positioning": "Creator and sponsor trust-building",
            "content_pillar": "Proof-based education",
            "hook_options": ["Why trust drives sponsorship ROI", "What creators want from sponsors", "How Sponzo de-risks partnerships"],
            "caption": raw.strip(),
            "cta": "Comment your biggest sponsorship challenge.",
            "hashtags": ["#CreatorEconomy", "#BrandPartnerships", "#Sponzo"],
            "gemini_image_prompt": "A modern social graphic about creator-sponsor trust, luxury black startup branding, premium UI aesthetics, dark cinematic typography",
            "review_checklist": [
                "Is the claim specific and believable?",
                "Is the tone audience-appropriate?",
                "Is the CTA clear and actionable?",
            ],
        }
        if not payload:
            return fallback

        merged = fallback.copy()
        merged.update(payload)
        return merged

    @staticmethod
    def _extract_json(raw: str) -> dict[str, object] | None:
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].strip()

        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return None

        try:
            parsed = json.loads(cleaned[start : end + 1])
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None
