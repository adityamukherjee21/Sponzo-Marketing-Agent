"""Typed payload models for content package generation and review."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Platform = Literal["linkedin", "instagram"]
Status = Literal["pending", "approved", "rejected"]


@dataclass(frozen=True)
class DraftPackage:
    package_id: str
    topic: str
    platform: Platform
    audience: str
    goal: str
    caption_markdown_path: Path
    image_path: Path | None
    pending_metadata_path: Path
    status: Status = "pending"
