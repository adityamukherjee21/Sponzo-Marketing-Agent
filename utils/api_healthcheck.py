"""Fast local runtime checks for Ollama text and local image adapter."""

from __future__ import annotations

import logging

from config import Settings
from integrations.local_image_adapter import LocalImageAdapter, LocalImageRequest
from integrations.ollama_client import OllamaClient, OllamaGenerationConfig
from utils.file_utils import utc_timestamp


def _mask_secret(value: str) -> str:
    if not value:
        return "<missing>"
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}...{value[-4:]}"


def run_api_healthcheck(settings: Settings, logger: logging.Logger) -> bool:
    """Run a fast runtime healthcheck without generating a full draft."""
    logger.info("Healthcheck: env audit (project root dotenv loading)")
    logger.info("OLLAMA_BASE_URL=%s", settings.ollama_base_url)
    logger.info("OLLAMA_MODEL=%s", settings.ollama_model)
    logger.info("LOCAL_IMAGE_PROVIDER=%s", settings.local_image_provider)
    logger.info("LOCAL_IMAGE_ENDPOINT=%s", _mask_secret(settings.local_image_endpoint))
    logger.info("LOCAL_IMAGE_MODEL=%s", settings.local_image_model)

    ollama_ok = _check_ollama(settings, logger)
    image_adapter_ok = _check_local_image_adapter(settings, logger)

    all_ok = ollama_ok and image_adapter_ok
    if all_ok:
        logger.info("Healthcheck passed")
    else:
        logger.error("Healthcheck failed")
    return all_ok


def _check_ollama(settings: Settings, logger: logging.Logger) -> bool:
    try:
        client = OllamaClient(
            model=settings.ollama_model,
            base_url=settings.ollama_base_url,
            request_timeout_seconds=settings.ollama_timeout_seconds,
            logger=logger,
            generation_config=OllamaGenerationConfig(max_tokens=48, temperature=0.0),
        )
        text = client.generate_text("Reply with exactly: OK")
        if not text.strip():
            raise ValueError("Empty Ollama response")
        logger.info("Ollama connected ✅")
        return True
    except Exception as exc:
        logger.error("Ollama healthcheck failed: %s", exc)
        return False


def _check_local_image_adapter(settings: Settings, logger: logging.Logger) -> bool:
    if settings.local_image_provider == "disabled":
        logger.info("Local image adapter disabled (fallback path active) ✅")
        return True

    try:
        image_client = LocalImageAdapter(
            model=settings.local_image_model,
            provider=settings.local_image_provider,
            endpoint_url=settings.local_image_endpoint,
            logger=logger,
            max_attempts=1,
        )
        request = LocalImageRequest(
            prompt="Minimal healthcheck image, simple abstract black and white geometric composition",
            output_dir=settings.generated_assets_dir / "healthcheck",
            file_stem=f"healthcheck-{utc_timestamp()}",
            variant_count=1,
        )
        results = image_client.generate_images(request)
        if not results:
            raise ValueError("No image returned by local image adapter")
        logger.info("Local image adapter connected ✅: %s", results[0].path)
        return True
    except Exception as exc:
        logger.error("Local image adapter healthcheck failed: %s", exc)
        return False
