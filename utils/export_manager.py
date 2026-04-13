"""Export packaging helpers for manual posting and future direct API publishing."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from utils.file_utils import utc_timestamp, write_json, write_text


def create_manual_posting_package(
    *,
    item: dict[str, Any],
    content_blocks: dict[str, Any],
    publishing_ready_dir: Path,
) -> dict[str, Any]:
    """Create a timestamped export package for approved content.

    Package format (V1 manual posting, V2 API-ready):
    - final_post.md
    - metadata.json
    - generated image (when available)
    """
    package_id = str(item.get("package_id", "unknown_package"))
    export_timestamp = utc_timestamp()
    export_dir = publishing_ready_dir / f"{package_id}-{export_timestamp}"
    export_dir.mkdir(parents=True, exist_ok=True)

    image_source = Path(str(item.get("image_path"))) if item.get("image_path") else None
    exported_image_path: Path | None = None
    if image_source and image_source.exists():
        exported_image_path = export_dir / image_source.name
        shutil.copy2(image_source, exported_image_path)

    final_post_md_path = export_dir / "final_post.md"
    write_text(final_post_md_path, _build_final_markdown(content_blocks))

    metadata_path = export_dir / "metadata.json"
    metadata = {
        "export_timestamp_utc": export_timestamp,
        "package_id": package_id,
        "campaign_id": item.get("campaign_id", "default_campaign"),
        "status": item.get("status", "approved"),
        "topic": item.get("topic"),
        "platform": item.get("platform"),
        "audience": item.get("audience"),
        "goal": item.get("goal"),
        "final_image_path": str(exported_image_path) if exported_image_path else None,
        "source_image_path": str(image_source) if image_source else None,
        "manual_posting_steps": {
            "step_1": "Use final_post.md for caption/copy.",
            "step_2": "Upload generated image from this package.",
            "step_3": "Publish manually on selected platform.",
        },
        "v2_api_payload": {
            "platform": item.get("platform"),
            "linkedin_post": content_blocks.get("linkedin_post"),
            "instagram_caption": content_blocks.get("instagram_caption"),
            "carousel_slides": content_blocks.get("carousel_slides"),
            "cta": content_blocks.get("cta"),
            "hashtags": content_blocks.get("hashtags"),
            "blog_outline": content_blocks.get("blog_outline"),
            "image_path": str(exported_image_path) if exported_image_path else None,
        },
        # Full snapshot preserves source decision context and content for audits/re-runs.
        "snapshot": {
            "item": item,
            "content_blocks": content_blocks,
        },
    }
    write_json(metadata_path, metadata)

    return {
        "export_dir": export_dir,
        "final_post_md_path": final_post_md_path,
        "metadata_path": metadata_path,
        "exported_image_path": exported_image_path,
        "export_timestamp_utc": export_timestamp,
    }


def _build_final_markdown(content_blocks: dict[str, Any]) -> str:
    slides = content_blocks.get("carousel_slides") or []
    blog_outline = content_blocks.get("blog_outline") or []
    hashtags = content_blocks.get("hashtags") or []

    slides_text = "\n".join(f"- {line}" for line in slides) if slides else "- N/A"
    outline_text = "\n".join(f"- {line}" for line in blog_outline) if blog_outline else "- N/A"
    hashtags_text = " ".join(str(tag) for tag in hashtags) if hashtags else "#Sponzo"

    return (
        "# Final Publishing Package\n\n"
        f"## Topic\n{content_blocks.get('topic', 'N/A')}\n\n"
        f"## LinkedIn Post\n{content_blocks.get('linkedin_post', 'N/A')}\n\n"
        f"## Instagram Caption\n{content_blocks.get('instagram_caption', 'N/A')}\n\n"
        f"## Carousel Slides\n{slides_text}\n\n"
        f"## CTA\n{content_blocks.get('cta', 'N/A')}\n\n"
        f"## Hashtags\n{hashtags_text}\n\n"
        f"## Blog Outline\n{outline_text}\n"
    )
