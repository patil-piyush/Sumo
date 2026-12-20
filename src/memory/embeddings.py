"""Fixed local embedding provider interface, Ollama /api/embed adapter, and offline fake."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from typing import Protocol

import httpx

from src.memory.db import DEFAULT_EMBEDDING_DIMENSIONS, DEFAULT_EMBEDDING_MODEL_ID


class EmbeddingError(RuntimeError):
    """Raised when generating vector embeddings fails."""


class EmbeddingProvider(Protocol):
    """Minimal provider-independent embedding interface."""

    @property
    def model_id(self) -> str: ...

    @property
    def dimensions(self) -> int: ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class OllamaEmbeddingProvider:
    """Local embedding adapter using Ollama's POST /api/embed endpoint (ADR-021)."""

    def __init__(
        self,
        *,
        model_id: str = DEFAULT_EMBEDDING_MODEL_ID,
        dimensions: int = DEFAULT_EMBEDDING_DIMENSIONS,
        host: str = "http://127.0.0.1:11434",
        timeout_seconds: float = 30.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._model_id = model_id
        self._dimensions = dimensions
        self._host = host.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._owns_client = http_client is None
        self._http = (
            http_client if http_client is not None else httpx.Client(timeout=timeout_seconds)
        )

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def close(self) -> None:
        if self._owns_client:
            self._http.close()

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            response = self._http.post(
                f"{self._host}/api/embed",
                json={"model": self._model_id, "input": list(texts), "truncate": True},
                timeout=self._timeout_seconds,
            )
        except httpx.RequestError as exc:
            raise EmbeddingError(
                f"Could not reach Ollama at {self._host} for embeddings. "
                f"Ensure Ollama is running and '{self._model_id}' is pulled."
            ) from exc

        if response.status_code == 404:
            raise EmbeddingError(
                f"Embedding model '{self._model_id}' is not pulled locally. "
                f"Run: ollama pull {self._model_id}"
            )
        if response.status_code >= 400:
            raise EmbeddingError(f"Ollama /api/embed failed with HTTP {response.status_code}.")

        try:
            data = response.json()
        except ValueError as exc:
            raise EmbeddingError("Ollama /api/embed returned invalid JSON.") from exc

        vectors = data.get("embeddings") if isinstance(data, dict) else None
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise EmbeddingError("Ollama /api/embed returned unexpected embedding count.")
        return [[float(x) for x in vec] for vec in vectors]


class FakeEmbeddingProvider:
    """Deterministic bag-of-words hashed unit vectors for offline tests (zero dependencies)."""

    def __init__(
        self,
        *,
        model_id: str = DEFAULT_EMBEDDING_MODEL_ID,
        dimensions: int = DEFAULT_EMBEDDING_DIMENSIONS,
    ) -> None:
        self._model_id = model_id
        self._dimensions = dimensions

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        results: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self._dimensions
            tokens = [tok for tok in text.lower().split() if tok]
            if not tokens:
                vec[0] = 1.0
            for tok in tokens:
                digest = hashlib.sha256(tok.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "little") % self._dimensions
                sign = 1.0 if digest[4] % 2 == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            results.append([v / norm for v in vec])
        return results
