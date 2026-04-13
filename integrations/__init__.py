"""External service clients (local Ollama text and local image adapter)."""

from .local_image_adapter import LocalImageAdapter, LocalImageRequest, LocalImageResult
from .ollama_client import OllamaClient

__all__ = ["OllamaClient", "LocalImageAdapter", "LocalImageRequest", "LocalImageResult"]
