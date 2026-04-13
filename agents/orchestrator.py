"""Main orchestration for draft creation, assets, memory use, and pending review packaging."""

from __future__ import annotations

import logging
from dataclasses import asdict

from agents.content_agent import ContentAgent
from agents.image_generation_agent import ImageGenerationAgent
from config import Settings
from integrations import LocalImageAdapter, OllamaClient
from utils.file_utils import slugify, utc_timestamp, write_json, write_text
from utils.memory_manager import get_best_topics, get_recent_topics, record_generated_topic
from utils.models import DraftPackage, Platform


class SponzoGrowthOrchestrator:
    """Coordinates content generation, image creation, and export packaging."""

    def __init__(self, settings: Settings, logger: logging.Logger) -> None:
        self.settings = settings
        self.logger = logger

        self.ollama_client = OllamaClient(
            model=settings.ollama_model,
            base_url=settings.ollama_base_url,
            request_timeout_seconds=settings.ollama_timeout_seconds,
            logger=logger,
        )
        self.content_agent = ContentAgent(self.ollama_client, logger=logger)

        self.image_agent: ImageGenerationAgent | None = None
        self.image_agent = ImageGenerationAgent(
            LocalImageAdapter(
                model=settings.local_image_model,
                provider=settings.local_image_provider,
                endpoint_url=settings.local_image_endpoint,
                logger=logger,
            )
        )
        self.logger.info("Local image adapter active ✅")
    def generate_draft_package(
        self,
        *,
        topic: str,
        platform: Platform,
        audience: str,
        goal: str,
        generate_image: bool,
    ) -> DraftPackage:
        package_id = f"{platform}-{slugify(topic)}-{utc_timestamp()}"
        best_topics = get_best_topics(self.settings.memory_file, limit=5)
        recent_topics = get_recent_topics(self.settings.memory_file, limit=8)
        content_output = self.content_agent.generate_content_package(
            topic=topic,
            platform=platform,
            audience=audience,
            goal=goal,
            recent_topics=recent_topics,
            best_topics=best_topics,
        )
        strategy = content_output.model_dump()

        record_generated_topic(
            self.settings.memory_file,
            topic=topic,
            platform=platform,
            package_id=package_id,
            campaign_id="default_campaign",
        )

        caption_markdown_path = self.settings.markdown_dir / f"{package_id}.md"
        caption_markdown = self._build_markdown(
            package_id=package_id,
            platform=platform,
            topic=topic,
            strategy=strategy,
        )
        write_text(caption_markdown_path, caption_markdown)

        image_generation = self._maybe_generate_image(
            generate_image=generate_image,
            package_id=package_id,
            strategy=strategy,
        )
        image_path = image_generation.get("primary_image_path")

        pending_metadata_path = self.settings.pending_dir / f"{package_id}.json"
        metadata = {
            "package_id": package_id,
            "topic": topic,
            "platform": platform,
            "audience": audience,
            "goal": goal,
            "status": "pending",
            "campaign_id": "default_campaign",
            "caption_markdown_path": str(caption_markdown_path),
            "image_path": str(image_path) if image_path else None,
            "image_variants": [str(path) for path in image_generation.get("variant_paths", [])],
            "image_fallback_used": bool(image_generation.get("fallback_used", False)),
            "strategy": strategy,
            "memory_context": {
                "recent_topics": recent_topics,
                "best_topics": best_topics,
            },
            "created_utc": utc_timestamp(),
            "manual_posting": {
                "step_1": "Review caption and image in dashboard",
                "step_2": "Approve package for publishing",
                "step_3": "Post manually to platform",
            },
        }
        write_json(pending_metadata_path, metadata)

        draft = DraftPackage(
            package_id=package_id,
            topic=topic,
            platform=platform,
            audience=audience,
            goal=goal,
            caption_markdown_path=caption_markdown_path,
            image_path=image_path,
            pending_metadata_path=pending_metadata_path,
        )

        self.logger.info("Draft package created: %s", asdict(draft))
        return draft

    def _maybe_generate_image(
        self,
        *,
        generate_image: bool,
        package_id: str,
        strategy: dict[str, object],
    ) -> dict[str, object]:
        if not generate_image:
            return {
                "primary_image_path": None,
                "variant_paths": [],
                "fallback_used": False,
            }

        if not self.image_agent:
            self.logger.warning(
                "Image generation requested but local image adapter is unavailable"
            )
            return {
                "primary_image_path": None,
                "variant_paths": [],
                "fallback_used": False,
            }

        gemini_image_prompt = str(
            strategy.get("gemini_image_prompt")
            or strategy.get("image_prompt")
            or "Sponzo brand growth campaign visual"
        )
        image_bundle = self.image_agent.generate_visual(
            gemini_image_prompt=gemini_image_prompt,
            output_dir=self.settings.image_dir,
            file_stem=package_id,
            variant_count=1,
        )

        primary = image_bundle.get("primary_image_path")
        if primary:
            self.logger.info("Image prepared at %s", primary)
        if image_bundle.get("fallback_used"):
            self.logger.warning("Fallback image used for %s", package_id)
        return image_bundle

    def _build_markdown(
        self,
        *,
        package_id: str,
        platform: Platform,
        topic: str,
        strategy: dict[str, object],
    ) -> str:
        hooks = strategy.get("carousel_slides") or strategy.get("hook_options") or []
        hashtags = strategy.get("hashtags") or []
        outline = strategy.get("blog_outline") or strategy.get("review_checklist") or []
        linkedin_post = strategy.get("linkedin_post") or strategy.get("caption") or "N/A"
        instagram_caption = strategy.get("instagram_caption") or strategy.get("caption") or "N/A"

        hook_lines = "\n".join(f"- {item}" for item in hooks) if hooks else "- N/A"
        hashtag_line = " ".join(hashtags) if hashtags else "#Sponzo"
        outline_lines = (
            "\n".join(f"- {item}" for item in outline) if outline else "- N/A"
        )

        return (
            f"# Sponzo Draft Package: {package_id}\n\n"
            f"## Platform\n{platform}\n\n"
            f"## Topic\n{topic}\n\n"
            f"## LinkedIn Post\n{linkedin_post}\n\n"
            f"## Instagram Caption\n{instagram_caption}\n\n"
            f"## Carousel Slides\n{hook_lines}\n\n"
            f"## CTA\n{strategy.get('cta', 'N/A')}\n\n"
            f"## Hashtags\n{hashtag_line}\n\n"
            f"## Gemini Image Prompt\n{strategy.get('gemini_image_prompt', strategy.get('image_prompt', 'N/A'))}\n\n"
            f"## Blog Outline\n{outline_lines}\n"
        )
