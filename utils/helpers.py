from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Iterable

import numpy as np

try:
    import tiktoken
except Exception:  # pragma: no cover
    tiktoken = None


class EmbeddingBackend:
    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model = None
        self._init_model()

    def _init_model(self) -> None:
        try:
            from sentence_transformers import SentenceTransformer

            # Avoid network downloads during service startup; fallback if not cached locally.
            self._model = SentenceTransformer(self.model_name, local_files_only=True)
        except Exception:
            self._model = None

    def encode(self, texts: list[str]) -> np.ndarray:
        if self._model is not None:
            return np.asarray(self._model.encode(texts))

        # Deterministic local fallback embedding from hash bytes.
        vectors = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            raw = np.frombuffer(digest * 24, dtype=np.uint8)[:384].astype(np.float32)
            vec = raw / (np.linalg.norm(raw) + 1e-8)
            vectors.append(vec)
        return np.vstack(vectors) if vectors else np.zeros((0, 384), dtype=np.float32)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def token_count(text: str) -> int:
    if tiktoken is None:
        return len(text.split())
    try:
        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except Exception:
        return len(text.split())


def flatten(items: Iterable[list[str]]) -> list[str]:
    out: list[str] = []
    for item in items:
        out.extend(item)
    return out
