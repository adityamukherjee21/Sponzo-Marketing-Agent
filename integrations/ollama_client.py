"""Local Ollama client for structured JSON marketing generation in V1."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Any
from urllib import error, request


@dataclass(frozen=True)
class OllamaRetryConfig:
    max_attempts: int = 3
    initial_backoff_seconds: float = 0.5
    max_backoff_seconds: float = 3.0


@dataclass(frozen=True)
class OllamaGenerationConfig:
    max_tokens: int = 900
    temperature: float = 0.7


class OllamaClient:
    """Local text generation wrapper using Ollama HTTP API.

    This preserves the same generate_text / generate_json interface used in V1.
    """

    def __init__(
        self,
        model: str,
        *,
        base_url: str = "http://127.0.0.1:11434",
        request_timeout_seconds: int = 180,
        logger: logging.Logger | None = None,
        retry_config: OllamaRetryConfig | None = None,
        generation_config: OllamaGenerationConfig | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.request_timeout_seconds = max(1, int(request_timeout_seconds))
        self.logger = logger or logging.getLogger("sponzo_growth_agent.ollama_client")
        self.retry_config = retry_config or OllamaRetryConfig()
        self.generation_config = generation_config or OllamaGenerationConfig()
        self._did_warmup = False

    def generate_text(self, prompt: str, *, system_prompt: str | None = None) -> str:
        self._warmup_once()
        started_at = time.monotonic()
        payload = {
            "model": self.model,
            "stream": False,
            "prompt": prompt,
            "system": system_prompt or "",
            "options": {
                "temperature": self.generation_config.temperature,
                "num_predict": self.generation_config.max_tokens,
            },
        }
        response = self._post_json_with_retry(endpoint="/api/generate", payload=payload)
        latency_seconds = time.monotonic() - started_at
        self.logger.info("Ollama response received in %.2fs", latency_seconds)
        text = str(response.get("response", "")).strip()
        if not text:
            raise ValueError("Ollama returned empty text response")
        return text

    def _warmup_once(self) -> None:
        """Warm up Ollama model once to reduce first-request timeout risk on cold starts."""
        if self._did_warmup:
            return
        try:
            self._post_json_with_retry(
                endpoint="/api/generate",
                payload={"model": self.model, "stream": False, "prompt": "warmup"},
            )
        except Exception as exc:
            # Keep generation flow resilient even if warmup fails.
            self.logger.debug("Ollama warmup ping failed: %s", exc)
        finally:
            self._did_warmup = True

    def generate_json(self, prompt: str, *, system_prompt: str | None = None) -> dict[str, Any]:
        raw_text = self.generate_text(prompt=prompt, system_prompt=system_prompt)
        parsed = self._parse_json(raw_text)
        if parsed is None:
            self.logger.error("Ollama returned non-JSON output", extra={"raw": raw_text[:500]})
            raise ValueError("Ollama output could not be parsed as JSON")
        return parsed

    def ping(self) -> bool:
        try:
            self._post_json_with_retry(
                endpoint="/api/generate",
                payload={"model": self.model, "stream": False, "prompt": "ping"},
            )
            return True
        except Exception:
            return False

    def _post_json_with_retry(self, *, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        delay = self.retry_config.initial_backoff_seconds
        for attempt in range(1, self.retry_config.max_attempts + 1):
            try:
                return self._post_json(endpoint=endpoint, payload=payload)
            except Exception as exc:
                last = attempt >= self.retry_config.max_attempts
                self.logger.warning(
                    "Ollama request failed on attempt %s/%s: %s",
                    attempt,
                    self.retry_config.max_attempts,
                    exc,
                )
                if last:
                    raise
                time.sleep(min(delay, self.retry_config.max_backoff_seconds))
                delay = min(delay * 2, self.retry_config.max_backoff_seconds)
        raise RuntimeError("Ollama retry loop ended unexpectedly")

    def _post_json(self, *, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            url=f"{self.base_url}{endpoint}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.request_timeout_seconds) as resp:
                raw = resp.read().decode("utf-8")
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"Connection error: {exc}") from exc

        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("Unexpected Ollama response shape")
        return parsed

    @staticmethod
    def _parse_json(raw_text: str) -> dict[str, Any] | None:
        candidate = raw_text.strip()
        if candidate.startswith("```"):
            candidate = candidate.strip("`")
            if candidate.startswith("json"):
                candidate = candidate[4:].strip()

        try:
            value = json.loads(candidate)
            return value if isinstance(value, dict) else None
        except json.JSONDecodeError:
            pass

        start = candidate.find("{")
        end = candidate.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return None

        try:
            value = json.loads(candidate[start : end + 1])
            return value if isinstance(value, dict) else None
        except json.JSONDecodeError:
            return None
