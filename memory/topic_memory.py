"""Simple JSON memory store for tracking high-performing content topics."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from utils.file_utils import read_json, write_json


class TopicMemoryStore:
    def __init__(self, memory_path: Path) -> None:
        self.memory_path = memory_path
        self.memory_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.memory_path.exists():
            self._init_store()

    def _init_store(self) -> None:
        write_json(
            self.memory_path,
            {
                "topics": {},
                "notes": [
                    "Seed memory with early campaign ideas and update with performance data."
                ],
            },
        )

    def get_top_topics(self, limit: int = 5) -> list[dict[str, Any]]:
        payload = read_json(self.memory_path, default={"topics": {}})
        topics: dict[str, dict[str, Any]] = payload.get("topics", {})

        ranked = sorted(
            [
                {"topic": topic_name, **topic_data}
                for topic_name, topic_data in topics.items()
            ],
            key=lambda item: (
                float(item.get("engagement_score", 0.0)),
                int(item.get("wins", 0)),
            ),
            reverse=True,
        )
        return ranked[:limit]

    def record_topic_feedback(self, topic: str, engagement_score: float) -> None:
        payload = read_json(self.memory_path, default={"topics": {}, "notes": []})
        topics = payload.setdefault("topics", {})
        topic_item = topics.setdefault(
            topic,
            {"engagement_score": 0.0, "wins": 0, "runs": 0},
        )

        old_score = float(topic_item.get("engagement_score", 0.0))
        runs = int(topic_item.get("runs", 0))
        new_score = ((old_score * runs) + engagement_score) / max(runs + 1, 1)

        topic_item["engagement_score"] = round(new_score, 3)
        topic_item["runs"] = runs + 1
        if engagement_score >= 0.7:
            topic_item["wins"] = int(topic_item.get("wins", 0)) + 1

        write_json(self.memory_path, payload)
