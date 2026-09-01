from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from typing import Protocol


TOKEN_PATTERN = re.compile(r"[a-z0-9+#./-]+", re.I)


class Embedder(Protocol):
    def embed_many(self, texts: list[str]) -> list[list[float]]:
        ...

    def embed(self, text: str) -> list[float]:
        ...

    def cosine(self, left: list[float], right: list[float]) -> float:
        ...


class HashingEmbedder:
    """Small deterministic embedder used when no local transformer model is available."""

    def __init__(self, dimensions: int = 256) -> None:
        self.dimensions = dimensions

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(text) for text in texts]

    def embed(self, text: str) -> list[float]:
        tokens = self._tokens(text)
        vector = [0.0] * self.dimensions
        if not tokens:
            return vector

        counts = Counter(tokens)
        for token, count in counts.items():
            index = self._stable_index(token)
            vector[index] += 1.0 + math.log(count)

        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]

    def cosine(self, left: list[float], right: list[float]) -> float:
        if not left or not right:
            return 0.0
        return max(0.0, min(1.0, sum(a * b for a, b in zip(left, right, strict=False))))

    def _tokens(self, text: str) -> list[str]:
        normalized = text.lower()
        tokens = TOKEN_PATTERN.findall(normalized)
        expanded = tokens[:]
        expanded.extend(f"{tokens[index]} {tokens[index + 1]}" for index in range(len(tokens) - 1))
        return expanded

    def _stable_index(self, token: str) -> int:
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        return int.from_bytes(digest, byteorder="big") % self.dimensions


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError("sentence-transformers is not installed.") from exc
        self.model = SentenceTransformer(model_name, local_files_only=True)

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        vectors = self.model.encode(texts, normalize_embeddings=True)
        return [self._to_list(vector) for vector in vectors]

    def embed(self, text: str) -> list[float]:
        vector = self.model.encode([text], normalize_embeddings=True)[0]
        return self._to_list(vector)

    def cosine(self, left: list[float], right: list[float]) -> float:
        if not left or not right:
            return 0.0
        return max(0.0, min(1.0, sum(a * b for a, b in zip(left, right, strict=False))))

    def _to_list(self, vector: object) -> list[float]:
        if hasattr(vector, "tolist"):
            return list(vector.tolist())
        return list(vector)  # type: ignore[arg-type]


def create_embedder(prefer_transformer: bool = True) -> Embedder:
    if prefer_transformer:
        try:
            return SentenceTransformerEmbedder()
        except Exception:
            pass
    return HashingEmbedder()
