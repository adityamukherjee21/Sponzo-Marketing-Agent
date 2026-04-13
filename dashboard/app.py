"""Streamlit approval dashboard for reviewing and routing Sponzo content packages."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

# Streamlit runs scripts by file path, so ensure project root is importable.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from agents.orchestrator import SponzoGrowthOrchestrator
from config import Settings, ensure_runtime_dirs, validate_required_api_keys
from utils.export_manager import create_manual_posting_package
from utils.file_utils import read_json, utc_timestamp, write_json
from utils.logging_utils import configure_logging
from utils.memory_manager import get_best_topics, update_topic_review


def _load_pending_items(pending_dir: Path) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    for path in sorted(pending_dir.glob("*.json"), reverse=True):
        payload = read_json(path, default={})
        if payload:
            payload["_path"] = str(path)
            items.append(payload)
    return items


def _safe_export_package(
    *,
    item: dict[str, object],
    content_blocks: dict[str, object],
    publishing_ready_dir: Path,
) -> dict[str, object] | None:
    """Export package with local handling so approval flow is never blocked by export failures."""
    try:
        return create_manual_posting_package(
            item=item,
            content_blocks=content_blocks,
            publishing_ready_dir=publishing_ready_dir,
        )
    except Exception as exc:  # pragma: no cover - Streamlit runtime path
        st.error(f"Export packaging failed: {exc}")
        return None


def _load_history_items(*, approved_dir: Path, rejected_dir: Path) -> list[dict[str, object]]:
    history: list[dict[str, object]] = []
    for folder, status in ((approved_dir, "approved"), (rejected_dir, "rejected")):
        for path in sorted(folder.glob("*.json"), reverse=True):
            payload = read_json(path, default={})
            if not payload:
                continue
            payload["status"] = status
            payload["_path"] = str(path)
            history.append(payload)
    return history


def _load_saved_items(approved_dir: Path) -> list[dict[str, object]]:
    saved: list[dict[str, object]] = []
    for path in sorted(approved_dir.glob("*.json"), reverse=True):
        payload = read_json(path, default={})
        if payload:
            payload["status"] = "approved"
            payload["_path"] = str(path)
            saved.append(payload)
    return saved


def _extract_content_blocks(item: dict[str, Any]) -> dict[str, Any]:
    """Normalize content schema across current and future generator versions."""
    strategy = item.get("strategy") if isinstance(item.get("strategy"), dict) else {}

    hashtags = strategy.get("hashtags") or []
    if isinstance(hashtags, str):
        hashtags = [hashtags]

    carousel_slides = strategy.get("carousel_slides") or strategy.get("hook_options") or []
    blog_outline = strategy.get("blog_outline") or strategy.get("review_checklist") or []

    return {
        "topic": item.get("topic") or strategy.get("topic") or "N/A",
        "linkedin_post": strategy.get("linkedin_post") or strategy.get("caption") or "N/A",
        "instagram_caption": strategy.get("instagram_caption") or strategy.get("caption") or "N/A",
        "carousel_slides": carousel_slides,
        "cta": strategy.get("cta") or "N/A",
        "hashtags": hashtags,
        "blog_outline": blog_outline,
        "gemini_image_prompt": strategy.get("gemini_image_prompt") or strategy.get("image_prompt") or "N/A",
    }


def _append_decision_log(
    *,
    logs_dir: Path,
    item: dict[str, object],
    decision: str,
    engagement_score: float,
) -> Path:
    """Write one JSONL event per review decision for future analytics/history pages."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    decision_path = logs_dir / "approval_decisions.jsonl"
    event = {
        "timestamp_utc": utc_timestamp(),
        "decision": decision,
        "package_id": item.get("package_id"),
        "topic": item.get("topic"),
        "platform": item.get("platform"),
        "audience": item.get("audience"),
        "goal": item.get("goal"),
        "engagement_score": engagement_score,
        "image_path": item.get("image_path"),
    }
    with decision_path.open("a", encoding="utf-8") as fp:
        fp.write(json.dumps(event, ensure_ascii=False) + "\n")
    return decision_path


def _update_status(item: dict[str, object], status: str, destination_dir: Path) -> Path:
    source_path = Path(str(item["_path"]))
    item["status"] = status
    item["reviewed_utc"] = utc_timestamp()
    item.pop("_path", None)

    destination_dir.mkdir(parents=True, exist_ok=True)
    target_path = destination_dir / source_path.name
    write_json(target_path, item)

    if source_path.exists():
        source_path.unlink()
    return target_path


def _inject_premium_theme() -> None:
    """Apply a premium, clean dashboard look while keeping Streamlit beginner-friendly."""
    st.markdown(
        """
        <style>
        .stApp {
            background: radial-gradient(circle at 10% 10%, #1f1f1f 0%, #0f0f10 45%, #080808 100%);
            color: #f2f2f2;
        }
        .block-container {
            max-width: 1180px;
            padding-top: 2rem;
        }
        h1, h2, h3 {
            letter-spacing: 0.3px;
        }
        .sponzo-card {
            background: rgba(255, 255, 255, 0.04);
            border: 1px solid rgba(255, 255, 255, 0.12);
            border-radius: 14px;
            padding: 14px 16px;
            margin-bottom: 12px;
        }
        .sponzo-muted {
            color: #b8b8b8;
            font-size: 0.92rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_content_preview(item: dict[str, object]) -> None:
    blocks = _extract_content_blocks(item)
    st.subheader("Content Package")

    st.markdown(f"<div class='sponzo-card'><b>Topic</b><br>{blocks['topic']}</div>", unsafe_allow_html=True)

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("### LinkedIn Post")
        st.write(blocks["linkedin_post"])

        st.markdown("### CTA")
        st.write(blocks["cta"])

        st.markdown("### Hashtags")
        st.write(" ".join(str(h) for h in blocks["hashtags"]) if blocks["hashtags"] else "N/A")

    with col_b:
        st.markdown("### Instagram Caption")
        st.write(blocks["instagram_caption"])

        st.markdown("### Gemini Image Prompt")
        st.caption(str(blocks["gemini_image_prompt"]))

    slides = blocks["carousel_slides"] if isinstance(blocks["carousel_slides"], list) else []
    st.markdown("### Carousel Slides")
    if slides:
        for idx, line in enumerate(slides, start=1):
            st.markdown(f"{idx}. {line}")
    else:
        st.caption("No carousel slides found.")

    outline = blocks["blog_outline"] if isinstance(blocks["blog_outline"], list) else []
    st.markdown("### Blog Outline")
    if outline:
        for idx, line in enumerate(outline, start=1):
            st.markdown(f"{idx}. {line}")
    else:
        st.caption("No blog outline found.")


def _render_image_preview(item: dict[str, object]) -> None:
    st.subheader("Generated Gemini Image")
    image_path = Path(str(item.get("image_path"))) if item.get("image_path") else None
    if image_path and image_path.exists():
        st.image(str(image_path), caption="Primary image", use_container_width=True)
    else:
        st.caption("No primary image found.")

    variants = item.get("image_variants")
    if isinstance(variants, list) and variants:
        st.markdown("### Image Variants")
        columns = st.columns(min(3, len(variants)))
        for idx, variant in enumerate(variants):
            variant_path = Path(str(variant))
            if not variant_path.exists():
                continue
            with columns[idx % len(columns)]:
                st.image(str(variant_path), caption=f"Variant {idx + 1}", use_container_width=True)


def main() -> None:
    settings = Settings.from_env()
    ensure_runtime_dirs(settings)
    logger = configure_logging(settings.logs_dir, settings.log_level)

    st.set_page_config(page_title="Sponzo Approval Dashboard", layout="wide")
    _inject_premium_theme()

    st.title("Sponzo Brand Growth Agent - Approval Dashboard")
    st.caption("Generate, review, approve, and track content in one streamlined workspace.")

    views = ["Generate", "Approval Queue", "Saved", "History"]
    if "active_view" not in st.session_state:
        st.session_state["active_view"] = "Generate"
    if "next_view" in st.session_state:
        st.session_state["active_view"] = st.session_state.pop("next_view")

    current_index = 0
    if st.session_state["active_view"] in views:
        current_index = views.index(st.session_state["active_view"])

    active_view = st.radio(
        "Navigate",
        views,
        index=current_index,
        horizontal=True,
        key="active_view_radio",
    )
    st.session_state["active_view"] = active_view

    if active_view == "Generate":
        st.subheader("Generate New Draft")
        st.caption("Use presets for faster generation and cleaner inputs.")

        platform_options = ["linkedin", "instagram"]
        audience_options = [
            {
                "value": "creators_and_sponsors",
                "label": "Primary: Creator + Brand Matchmaking",
            },
            {
                "value": "brand_marketers",
                "label": "Primary: Brand Marketing Teams",
            },
            {
                "value": "creators",
                "label": "Primary: Creators and Influencers",
            },
            {
                "value": "startup_founders",
                "label": "Secondary: Startup Founders",
            },
            {
                "value": "investors",
                "label": "Secondary: Investors and Advisors",
            },
            {
                "value": "general_audience",
                "label": "Secondary: General Audience",
            },
            {
                "value": "custom",
                "label": "Custom Audience",
            },
        ]
        goal_options = [
            {
                "value": "platform_credibility_and_trust",
                "label": "Build Platform Trust and Credibility",
            },
            {
                "value": "creator_acquisition",
                "label": "Increase Creator Sign-ups",
            },
            {
                "value": "brand_acquisition",
                "label": "Increase Brand Sign-ups",
            },
            {
                "value": "campaign_activation",
                "label": "Drive Campaign Activations",
            },
            {
                "value": "thought_leadership",
                "label": "Strengthen Founder and Brand Authority",
            },
            {
                "value": "community_awareness",
                "label": "Grow Awareness in Student and Creator Communities",
            },
            {
                "value": "custom",
                "label": "Custom Goal",
            },
        ]

        with st.form("generate_form", clear_on_submit=False):
            topic = st.text_input("Topic", placeholder="Enter campaign topic...")
            platform = st.selectbox("Platform", platform_options)

            audience_choice = st.selectbox(
                "Primary/Secondary Audience",
                audience_options,
                index=0,
                format_func=lambda option: str(option["label"]),
            )
            audience_custom = ""
            if audience_choice["value"] == "custom":
                audience_custom = st.text_input(
                    "Custom audience",
                    placeholder="e.g., campus creator clubs and brand partnerships leads",
                )

            goal_choice = st.selectbox(
                "Content Goal",
                goal_options,
                index=0,
                format_func=lambda option: str(option["label"]),
            )
            goal_custom = ""
            if goal_choice["value"] == "custom":
                goal_custom = st.text_input(
                    "Custom goal",
                    placeholder="e.g., increase qualified brand inquiries from LinkedIn",
                )

            generate_image = st.checkbox("Generate image", value=True)
            submitted = st.form_submit_button("Run Generation", type="primary", use_container_width=True)

        if submitted:
            resolved_audience = (
                audience_custom.strip()
                if audience_choice["value"] == "custom"
                else audience_choice["value"]
            ) or settings.default_audience
            resolved_goal = (
                goal_custom.strip()
                if goal_choice["value"] == "custom"
                else goal_choice["value"]
            ) or settings.default_goal

            if not topic.strip():
                st.warning("Topic is required.")
            else:
                progress = st.progress(5, text="Validating inputs...")
                try:
                    validate_required_api_keys(settings, needs_image=generate_image)
                    progress.progress(20, text="Initializing generation engine...")
                    orchestrator = SponzoGrowthOrchestrator(settings=settings, logger=logger)
                    progress.progress(45, text="Generating content and visual assets...")
                    package = orchestrator.generate_draft_package(
                        topic=topic.strip(),
                        platform=platform,
                        audience=resolved_audience,
                        goal=resolved_goal,
                        generate_image=generate_image,
                    )
                    progress.progress(100, text="Draft created successfully.")
                    st.session_state["last_generated_package_id"] = package.package_id
                    st.success(f"Draft generated: {package.package_id}")
                    st.caption(f"Pending metadata: {package.pending_metadata_path}")
                    st.session_state["next_view"] = "Approval Queue"
                    st.rerun()
                except Exception as exc:
                    progress.progress(100, text="Generation failed.")
                    st.error(f"Generation failed: {exc}")

    elif active_view == "Approval Queue":
        top_topics = get_best_topics(settings.memory_file, limit=5)
        with st.expander("Top Performing Topics (Memory)", expanded=False):
            st.json(top_topics)

        pending_items = _load_pending_items(settings.pending_dir)
        if not pending_items:
            st.info("No pending packages. Generate drafts via the CLI first.")
            return

        campaigns = sorted({str(item.get("campaign_id", "default_campaign")) for item in pending_items})
        selected_campaign = st.selectbox("Campaign", campaigns)
        filtered_items = [
            item for item in pending_items if str(item.get("campaign_id", "default_campaign")) == selected_campaign
        ]

        options = {
            f"{item.get('package_id', 'unknown')} | {item.get('platform', 'unknown')} | {item.get('topic', 'unknown')}": item
            for item in filtered_items
        }
        option_labels = list(options.keys())
        default_index = 0
        last_generated_package_id = st.session_state.get("last_generated_package_id", "")
        if last_generated_package_id:
            for idx, label in enumerate(option_labels):
                if str(last_generated_package_id) in label:
                    default_index = idx
                    break
        selected_label = st.selectbox("Pending package", option_labels, index=default_index)
        selected = options[selected_label]

        left, right = st.columns([2, 1])

        with left:
            _render_content_preview(selected)

        with right:
            st.subheader("Metadata")
            st.json(
                {
                    "package_id": selected.get("package_id"),
                    "campaign_id": selected.get("campaign_id", "default_campaign"),
                    "topic": selected.get("topic"),
                    "platform": selected.get("platform"),
                    "audience": selected.get("audience"),
                    "goal": selected.get("goal"),
                    "created_utc": selected.get("created_utc"),
                    "fallback_used": selected.get("image_fallback_used", False),
                }
            )

            _render_image_preview(selected)

            st.subheader("V2 Publishing Integration")
            st.caption(
                "Prepared payload for direct publishing integration (kept disabled in V1)."
            )
            st.code(
                json.dumps(
                    {
                        "package_id": selected.get("package_id"),
                        "platform": selected.get("platform"),
                        "linkedin_post": _extract_content_blocks(selected).get("linkedin_post"),
                        "instagram_caption": _extract_content_blocks(selected).get("instagram_caption"),
                        "image_path": selected.get("image_path"),
                        "status": selected.get("status", "pending"),
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                language="json",
            )

        st.subheader("Review Decision")
        score = st.slider(
            "Optional engagement score feedback",
            min_value=0.0,
            max_value=1.0,
            value=0.7,
            step=0.05,
        )

        approve_col, reject_col = st.columns(2)
        with approve_col:
            if st.button("Approve", type="primary", use_container_width=True):
                target = _update_status(selected, "approved", settings.approved_dir)
                content_blocks = _extract_content_blocks(selected)
                export_result = _safe_export_package(
                    item=selected,
                    content_blocks=content_blocks,
                    publishing_ready_dir=settings.publishing_ready_dir,
                )
                update_topic_review(
                    settings.memory_file,
                    topic=str(selected.get("topic", "unknown")),
                    package_id=str(selected.get("package_id", "unknown")),
                    approval_status="approved",
                    engagement_score=score,
                )
                log_file = _append_decision_log(
                    logs_dir=settings.logs_dir,
                    item=selected,
                    decision="approved",
                    engagement_score=score,
                )
                st.success(f"Approved. Metadata moved to: {target}")
                st.caption(f"Decision log updated: {log_file}")
                if export_result:
                    st.caption(f"Export package: {export_result['export_dir']}")
                    st.caption(f"final_post.md: {export_result['final_post_md_path']}")
                    st.caption(f"metadata.json: {export_result['metadata_path']}")
                    if export_result.get("exported_image_path"):
                        st.caption(
                            f"Generated image: {export_result['exported_image_path']}"
                        )
                st.info("V1: post manually. V2: same payload can be sent to platform APIs.")
                st.rerun()

        with reject_col:
            if st.button("Reject", use_container_width=True):
                target = _update_status(selected, "rejected", settings.rejected_dir)
                update_topic_review(
                    settings.memory_file,
                    topic=str(selected.get("topic", "unknown")),
                    package_id=str(selected.get("package_id", "unknown")),
                    approval_status="rejected",
                    engagement_score=score,
                )
                log_file = _append_decision_log(
                    logs_dir=settings.logs_dir,
                    item=selected,
                    decision="rejected",
                    engagement_score=score,
                )
                st.warning(f"Rejected. Metadata moved to: {target}")
                st.caption(f"Decision log updated: {log_file}")
                st.rerun()

    elif active_view == "Saved":
        st.subheader("Saved (Approved) Content")
        st.caption("Review approved posts ready for publishing and export tracking.")

        saved_items = _load_saved_items(settings.approved_dir)
        if not saved_items:
            st.info("No approved content yet.")
        else:
            options = {
                f"{item.get('package_id', 'unknown')} | {item.get('platform', 'unknown')} | {item.get('topic', 'unknown')}": item
                for item in saved_items
            }
            selected_label = st.selectbox("Approved package", list(options.keys()))
            selected = options[selected_label]

            left, right = st.columns([2, 1])
            with left:
                _render_content_preview(selected)
            with right:
                st.subheader("Metadata")
                st.json(
                    {
                        "package_id": selected.get("package_id"),
                        "campaign_id": selected.get("campaign_id", "default_campaign"),
                        "topic": selected.get("topic"),
                        "platform": selected.get("platform"),
                        "audience": selected.get("audience"),
                        "goal": selected.get("goal"),
                        "created_utc": selected.get("created_utc"),
                        "reviewed_utc": selected.get("reviewed_utc"),
                    }
                )
                _render_image_preview(selected)

    else:
        st.subheader("Content History")
        st.caption("Foundation for future campaign analytics and publishing audit trails.")

        history_items = _load_history_items(
            approved_dir=settings.approved_dir,
            rejected_dir=settings.rejected_dir,
        )
        if not history_items:
            st.info("No approved or rejected content yet.")
        else:
            status_filter = st.selectbox("Filter by status", ["all", "approved", "rejected"])
            visible = (
                history_items
                if status_filter == "all"
                else [item for item in history_items if item.get("status") == status_filter]
            )
            st.write(f"Showing {len(visible)} history items")
            st.dataframe(
                [
                    {
                        "package_id": item.get("package_id"),
                        "status": item.get("status"),
                        "topic": item.get("topic"),
                        "platform": item.get("platform"),
                        "created_utc": item.get("created_utc"),
                        "reviewed_utc": item.get("reviewed_utc"),
                        "campaign_id": item.get("campaign_id", "default_campaign"),
                    }
                    for item in visible
                ],
                use_container_width=True,
                hide_index=True,
            )


if __name__ == "__main__":
    main()
