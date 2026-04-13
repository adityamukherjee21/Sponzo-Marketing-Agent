"""JSON memory manager for topic freshness and performance optimization signals."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from utils.file_utils import read_json, utc_timestamp


def _default_memory() -> dict[str, Any]:
    return {
        "generated_topics": [],
        "topic_stats": {},
        "notes": [
            "V1 memory store for topic freshness and engagement placeholders.",
            "Designed for V2 auto-optimization and campaign-level learning.",
        ],
    }


def load_memory(memory_path: Path) -> dict[str, Any]:
    """Load memory JSON safely, creating defaults if missing or empty."""
    payload = read_json(memory_path, default=_default_memory())

    if not payload:
        payload = _default_memory()
    return _normalize_memory_payload(payload)


def save_memory(memory_path: Path, payload: dict[str, Any]) -> None:
    """Persist memory JSON atomically to protect against partial writes."""
    normalized = _normalize_memory_payload(payload)
    memory_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = memory_path.with_suffix(".tmp")

    import json

    with temp_path.open("w", encoding="utf-8") as fp:
        json.dump(normalized, fp, indent=2, ensure_ascii=False)
    os.replace(temp_path, memory_path)


def _normalize_memory_payload(payload: dict[str, Any]) -> dict[str, Any]:
    normalized = {
        "generated_topics": payload.get("generated_topics", []),
        "topic_stats": payload.get("topic_stats", {}),
        "notes": payload.get("notes", _default_memory()["notes"]),
    }

    if not isinstance(normalized["generated_topics"], list):
        normalized["generated_topics"] = []
    if not isinstance(normalized["topic_stats"], dict):
        normalized["topic_stats"] = {}
    if not isinstance(normalized["notes"], list):
        normalized["notes"] = _default_memory()["notes"]

    # Keep memory bounded for beginner-friendly local JSON workflows.
    normalized["generated_topics"] = normalized["generated_topics"][-5000:]
    return normalized


def get_recent_topics(memory_path: Path, limit: int = 10) -> list[str]:
    """Return most recent generated topic names for repetition control."""
    payload = load_memory(memory_path)
    history = payload.get("generated_topics", [])

    names: list[str] = []
    for item in reversed(history):
        topic = str(item.get("topic", "")).strip()
        if topic and topic not in names:
            names.append(topic)
        if len(names) >= max(1, limit):
            break
    return names


def get_best_topics(memory_path: Path, limit: int = 5) -> list[dict[str, Any]]:
    """Return top performing topics ranked by engagement, then approvals, then runs."""
    payload = load_memory(memory_path)
    stats: dict[str, dict[str, Any]] = payload.get("topic_stats", {})

    ranked = sorted(
        [
            {
                "topic": topic,
                **item,
            }
            for topic, item in stats.items()
        ],
        key=lambda row: (
            float(row.get("avg_engagement_score", 0.0)),
            int(row.get("approvals", 0)),
            int(row.get("runs", 0)),
        ),
        reverse=True,
    )
    return ranked[: max(1, limit)]


def record_generated_topic(
    memory_path: Path,
    *,
    topic: str,
    platform: str,
    package_id: str,
    campaign_id: str = "default_campaign",
) -> None:
    """Append a generation event with placeholders for later review metrics."""
    payload = load_memory(memory_path)

    payload["generated_topics"].append(
        {
            "topic": topic,
            "platform": platform,
            "campaign_id": campaign_id,
            "package_id": package_id,
            "created_utc": utc_timestamp(),
            "approval_status": "pending",
            "engagement_score": None,
        }
    )

    stats = payload.setdefault("topic_stats", {})
    topic_stats = stats.setdefault(
        topic,
        {
            "runs": 0,
            "avg_engagement_score": 0.0,
            "approvals": 0,
            "rejections": 0,
            "pending": 0,
            "last_status": "pending",
            "last_generated_utc": None,
        },
    )

    topic_stats["runs"] = int(topic_stats.get("runs", 0)) + 1
    topic_stats["pending"] = int(topic_stats.get("pending", 0)) + 1
    topic_stats["last_status"] = "pending"
    topic_stats["last_generated_utc"] = utc_timestamp()

    save_memory(memory_path, payload)


def update_topic_review(
    memory_path: Path,
    *,
    topic: str,
    package_id: str,
    approval_status: str,
    engagement_score: float | None,
) -> None:
    """Update approval status and optional score after human review."""
    payload = load_memory(memory_path)

    for item in payload.get("generated_topics", []):
        if str(item.get("package_id")) != package_id:
            continue
        item["approval_status"] = approval_status
        if engagement_score is not None:
            item["engagement_score"] = float(engagement_score)
        item["reviewed_utc"] = utc_timestamp()
        break

    stats = payload.setdefault("topic_stats", {})
    topic_stats = stats.setdefault(
        topic,
        {
            "runs": 0,
            "avg_engagement_score": 0.0,
            "approvals": 0,
            "rejections": 0,
            "pending": 0,
            "last_status": "pending",
            "last_generated_utc": None,
        },
    )

    if int(topic_stats.get("pending", 0)) > 0:
        topic_stats["pending"] = int(topic_stats.get("pending", 0)) - 1

    if approval_status == "approved":
        topic_stats["approvals"] = int(topic_stats.get("approvals", 0)) + 1
    elif approval_status == "rejected":
        topic_stats["rejections"] = int(topic_stats.get("rejections", 0)) + 1

    if engagement_score is not None:
        total_runs = max(int(topic_stats.get("runs", 0)), 1)
        current_avg = float(topic_stats.get("avg_engagement_score", 0.0))
        updated_avg = ((current_avg * (total_runs - 1)) + float(engagement_score)) / total_runs
        topic_stats["avg_engagement_score"] = round(updated_avg, 3)

    topic_stats["last_status"] = approval_status
    save_memory(memory_path, payload)
