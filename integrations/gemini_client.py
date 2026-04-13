"""Local pluggable image adapter prepared for FLUX Schnell / Stable Diffusion."""

from __future__ import annotations

import base64
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib import error, request


@dataclass(frozen=True)
class GeminiImageRequest:
    """Request contract for modular image generation.

    Keeping this explicit makes V2 carousel/multi-variant support straightforward.
    """

    prompt: str
    output_dir: Path
    file_stem: str
    variant_count: int = 1
    style_preset: str = (
        "luxury black startup branding, creator economy, Sponzo premium UI feel, "
        "dark cinematic typography"
    )


@dataclass(frozen=True)
class GeminiImageResult:
    """Single generated image result."""

    path: Path
    variant_index: int


class GeminiImageClient:
    """Compatibility wrapper kept to avoid changing V1 call sites.

    Internally routes image generation to configurable local providers.
    """

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        logger: logging.Logger | None = None,
        max_attempts: int = 3,
        provider: str = "disabled",
        endpoint_url: str = "",
    ) -> None:
        _ = api_key  # Not required in local mode; kept for compatibility.
        self.model_name = model
        self.logger = logger or logging.getLogger("sponzo_growth_agent.gemini_client")
        self.max_attempts = max_attempts
        self.provider = _build_provider(
            provider=provider,
            endpoint_url=endpoint_url,
            model_name=model,
            logger=self.logger,
        )

    def generate_images(self, request: GeminiImageRequest) -> list[GeminiImageResult]:
        """Generate one or more PNG variants for future carousel workflows."""
        results: list[GeminiImageResult] = []
        request.output_dir.mkdir(parents=True, exist_ok=True)

        for variant in range(1, request.variant_count + 1):
            output_path = request.output_dir / f"{request.file_stem}-v{variant}.png"
            final_prompt = self._compose_prompt(request.prompt, request.style_preset, variant)
            image_bytes = self._generate_image_bytes_with_retry(final_prompt)
            if not image_bytes:
                self.logger.warning("No image bytes returned for variant %s", variant)
                continue

            with output_path.open("wb") as fp:
                fp.write(image_bytes)
            results.append(GeminiImageResult(path=output_path, variant_index=variant))

        return results

    def _generate_image_bytes_with_retry(self, prompt: str) -> bytes | None:
        delay_seconds = 1.0
        for attempt in range(1, self.max_attempts + 1):
            try:
                image_bytes = self._generate_image_bytes(prompt)
                if image_bytes:
                    return image_bytes
                raise ValueError("No image bytes returned by Gemini API")
            except Exception as exc:
                is_last = attempt >= self.max_attempts
                self.logger.warning(
                    "Local image generation failed on attempt %s/%s: %s",
                    attempt,
                    self.max_attempts,
                    exc,
                )
                if is_last:
                    self.logger.error("Local image generation exhausted retries")
                    return None
                time.sleep(delay_seconds)
                delay_seconds = min(delay_seconds * 2, 6.0)

        return None

    def _generate_image_bytes(self, prompt: str) -> bytes | None:
        return self.provider.generate(prompt)

    @staticmethod
    def _compose_prompt(base_prompt: str, style_preset: str, variant: int) -> str:
        return (
            f"{base_prompt}\n\n"
            f"Visual style direction: {style_preset}.\n"
            f"Variant: {variant}. Keep typography bold and cinematic with premium contrast."
        )

    @staticmethod
    def _extract_image_bytes(response: object) -> bytes | None:
        # First try modern SDK's helper text flow for completeness.
        text = getattr(response, "text", None)
        if isinstance(text, bytes) and text:
            return text

        candidates = getattr(response, "candidates", None) or []
        for candidate in candidates:
            content = getattr(candidate, "content", None)
            if not content:
                continue
            for part in getattr(content, "parts", []) or []:
                inline_data = getattr(part, "inline_data", None)
                if not inline_data:
                    continue
                data = getattr(inline_data, "data", None)
                if not data:
                    continue
                if isinstance(data, bytes):
                    return data
                if isinstance(data, str):
                    try:
                        return base64.b64decode(data)
                    except Exception:
                        continue
        return None

    @staticmethod
    def _extract_generated_images_bytes(response: object) -> bytes | None:
        generated_images = getattr(response, "generated_images", None) or []
        for item in generated_images:
            image_obj = getattr(item, "image", None)
            if not image_obj:
                continue
            image_bytes = (
                getattr(image_obj, "image_bytes", None)
                or getattr(image_obj, "bytes", None)
                or getattr(image_obj, "data", None)
            )
            if isinstance(image_bytes, bytes):
                return image_bytes
            if isinstance(image_bytes, str):
                try:
                    return base64.b64decode(image_bytes)
                except Exception:
                    continue
        return None


class ImageProvider(ABC):
    @abstractmethod
    def generate(self, prompt: str) -> bytes | None:
        """Return PNG bytes or None."""


class DisabledImageProvider(ImageProvider):
    def generate(self, prompt: str) -> bytes | None:
        _ = prompt
        return None


class HttpJsonImageProvider(ImageProvider):
    """Generic local provider adapter for FLUX/SD-compatible HTTP APIs.

    Expected request JSON:
    {
      "prompt": "...",
      "model": "..."
    }
    Expected response JSON with one of:
    - {"image_base64": "..."}
    - {"images": ["..."]}
    """

    def __init__(self, *, endpoint_url: str, model_name: str, logger: logging.Logger) -> None:
        self.endpoint_url = endpoint_url
        self.model_name = model_name
        self.logger = logger

    def generate(self, prompt: str) -> bytes | None:
        body = json.dumps({"prompt": prompt, "model": self.model_name}).encode("utf-8")
        req = request.Request(
            url=self.endpoint_url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=60) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            self.logger.debug("Local image provider HTTP error: %s %s", exc.code, detail)
            return None
        except Exception as exc:
            self.logger.debug("Local image provider request failed: %s", exc)
            return None

        return self._extract_base64_payload(payload)

    @staticmethod
    def _extract_base64_payload(payload: Any) -> bytes | None:
        if not isinstance(payload, dict):
            return None

        image_base64 = payload.get("image_base64")
        if isinstance(image_base64, str):
            try:
                return base64.b64decode(image_base64)
            except Exception:
                return None

        images = payload.get("images")
        if isinstance(images, list) and images and isinstance(images[0], str):
            try:
                return base64.b64decode(images[0])
            except Exception:
                return None
        return None


def _build_provider(
    *,
    provider: str,
    endpoint_url: str,
    model_name: str,
    logger: logging.Logger,
) -> ImageProvider:
    key = provider.strip().lower()
    if key in {"flux", "stable-diffusion", "sd", "local-http"} and endpoint_url:
        return HttpJsonImageProvider(
            endpoint_url=endpoint_url,
            model_name=model_name,
            logger=logger,
        )
    return DisabledImageProvider()
