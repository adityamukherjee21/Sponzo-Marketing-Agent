"""Centralized environment configuration and project paths."""

from dataclasses import dataclass
import importlib
from pathlib import Path
import os

def load_dotenv() -> None:
    try:
        dotenv_module = importlib.import_module("dotenv")
    except ModuleNotFoundError:
        return None
    load_fn = getattr(dotenv_module, "load_dotenv", None)
    if callable(load_fn):
        load_fn()
    return None

load_dotenv()


@dataclass(frozen=True)
class Settings:
    root_dir: Path
    ollama_base_url: str
    ollama_model: str
    ollama_timeout_seconds: int
    local_image_provider: str
    local_image_endpoint: str
    local_image_model: str
    default_audience: str
    default_goal: str
    log_level: str
    outputs_dir: Path
    markdown_dir: Path
    image_dir: Path
    pending_dir: Path
    publishing_ready_dir: Path
    approved_dir: Path
    rejected_dir: Path
    logs_dir: Path
    memory_file: Path
    assets_dir: Path
    templates_dir: Path
    generated_assets_dir: Path
    brand_assets_dir: Path

    @classmethod
    def from_env(cls) -> "Settings":
        root_dir = Path(__file__).resolve().parent
        outputs_dir = root_dir / "outputs"
        assets_dir = root_dir / "assets"

        return cls(
            root_dir=root_dir,
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            ollama_model=os.getenv("OLLAMA_MODEL", "qwen2.5:7b"),
            ollama_timeout_seconds=int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "180")),
            local_image_provider=os.getenv("LOCAL_IMAGE_PROVIDER", "disabled"),
            local_image_endpoint=os.getenv("LOCAL_IMAGE_ENDPOINT", ""),
            local_image_model=os.getenv("LOCAL_IMAGE_MODEL", "flux-schnell"),
            default_audience=os.getenv("DEFAULT_AUDIENCE", "creators_and_sponsors"),
            default_goal=os.getenv(
                "DEFAULT_GOAL", "platform_credibility_and_trust"
            ),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            outputs_dir=outputs_dir,
            markdown_dir=outputs_dir / "markdown",
            image_dir=assets_dir / "generated" / "images",
            pending_dir=outputs_dir / "pending",
            publishing_ready_dir=outputs_dir / "publishing-ready",
            approved_dir=outputs_dir / "approved",
            rejected_dir=outputs_dir / "rejected",
            logs_dir=root_dir / "logs",
            memory_file=root_dir / "memory" / "topic_memory.json",
            assets_dir=assets_dir,
            templates_dir=assets_dir / "templates",
            generated_assets_dir=assets_dir / "generated",
            brand_assets_dir=assets_dir / "brand",
        )


def ensure_runtime_dirs(settings: Settings) -> None:
    """Create runtime directories if they do not already exist."""
    for path in [
        settings.outputs_dir,
        settings.markdown_dir,
        settings.image_dir,
        settings.pending_dir,
        settings.publishing_ready_dir,
        settings.approved_dir,
        settings.rejected_dir,
        settings.logs_dir,
        settings.memory_file.parent,
        settings.assets_dir,
        settings.templates_dir,
        settings.generated_assets_dir,
        settings.brand_assets_dir,
    ]:
        path.mkdir(parents=True, exist_ok=True)


def validate_required_api_keys(settings: Settings, *, needs_image: bool) -> None:
    """Validate local runtime configuration for V1 local AI mode."""
    if not settings.ollama_model:
        raise ValueError("OLLAMA_MODEL is required for local text generation")
    if needs_image and settings.local_image_provider != "disabled" and not settings.local_image_endpoint:
        raise ValueError("LOCAL_IMAGE_ENDPOINT is required when LOCAL_IMAGE_PROVIDER is enabled")
