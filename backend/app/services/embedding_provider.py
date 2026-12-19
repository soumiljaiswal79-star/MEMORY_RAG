import hashlib
import math
import re
from abc import ABC, abstractmethod
from functools import lru_cache

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.status import ComponentStatus, integration_registry

logger = get_logger(__name__)

_TOKEN_RE = re.compile(r"[a-zA-Z0-9\+\#\.]{2,}")

# Compact synonym/concept expansion map to make local mock embeddings semantically useful
# while still explicitly labelled as mock.
_CONCEPT_CLUSTERS = {
    "cctv": ["camera", "surveillance", "video", "analytics", "opencv", "yolo", "yolov8", "detection"],
    "camera": ["cctv", "video", "surveillance", "opencv"],
    "vision": ["opencv", "yolo", "yolov8", "image", "video", "detection", "cctv"],
    "opencv": ["vision", "video", "cctv", "detection", "yolo"],
    "yolov8": ["yolo", "detection", "vision", "cctv", "opencv"],
    "java": ["language", "programming", "competitive", "dsa", "cp"],
    "c++": ["cpp", "language", "programming", "competitive", "dsa", "cp"],
    "cpp": ["c++", "language", "programming", "competitive", "dsa", "cp"],
    "competitive": ["cp", "algorithms", "dsa", "contest", "leetcode", "codeforces"],
    "database": ["postgres", "postgresql", "sql", "storage", "db", "qdrant", "neo4j"],
    "postgresql": ["postgres", "database", "sql", "db"],
    "postgres": ["postgresql", "database", "sql", "db"],
    "deploy": ["deployment", "docker", "kubernetes", "k8s", "compose", "infra", "hosting"],
    "deployment": ["deploy", "docker", "kubernetes", "k8s", "compose", "infra"],
    "docker": ["container", "compose", "deployment", "deploy", "infra"],
    "kubernetes": ["k8s", "container", "deployment", "deploy", "orchestration"],
    "backend": ["api", "fastapi", "python", "server", "rest"],
    "frontend": ["react", "typescript", "vite", "tailwind", "ui"],
    "rag": ["retrieval", "memory", "embeddings", "vector", "bm25", "rerank"],
    "ml": ["machine", "learning", "ai", "model", "neural", "training"],
    "ai": ["ml", "llm", "model", "gemini", "openai", "agent"],
}


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


class EmbeddingProvider(ABC):
    mode: str = "mock"
    provider_name: str = "mock"
    dimension: int = 384

    @abstractmethod
    def embed(self, text: str) -> list[float]:
        ...

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(t) for t in texts]


class DeterministicHashEmbeddingProvider(EmbeddingProvider):
    """Clearly-labelled mock embedding provider using weighted feature hashing & char n-grams."""

    mode = "mock"
    provider_name = "hash-tfidf-mock"

    def __init__(self, dimension: int = 384):
        self.dimension = dimension

    def _add_feature(self, vec: list[float], token: str, weight: float) -> None:
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest, "little")
        idx = h % self.dimension
        sign = 1.0 if ((h >> 32) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        if not text:
            return vec
        tokens = [t.lower() for t in _TOKEN_RE.findall(text)]
        stop = {"the", "and", "for", "that", "this", "with", "from", "are", "was", "have", "been", "will", "you", "your", "about", "what", "when", "how", "let", "lets", "can", "into", "not", "but", "our", "its", "they", "them", "his", "her"}
        filtered = [t for t in tokens if t not in stop]
        if not filtered:
            filtered = tokens

        for tok in filtered:
            self._add_feature(vec, f"w:{tok}", 1.8)
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    self._add_feature(vec, f"g:{tok[i:i+3]}", 0.35)
            # Soft concept cluster projection
            for related in _CONCEPT_CLUSTERS.get(tok, []):
                self._add_feature(vec, f"c:{related}", 0.55)

        for i in range(len(filtered) - 1):
            self._add_feature(vec, f"b:{filtered[i]}_{filtered[i+1]}", 0.7)

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [round(v / norm, 6) for v in vec]
        return vec


class SentenceTransformerEmbeddingProvider(EmbeddingProvider):
    mode = "real"
    provider_name = "sentence-transformers"

    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer  # type: ignore

        self._model = SentenceTransformer(model_name)
        self.provider_name = f"sentence-transformers:{model_name}"
        self.dimension = int(self._model.get_sentence_embedding_dimension())

    def embed(self, text: str) -> list[float]:
        return [float(x) for x in self._model.encode(text, normalize_embeddings=True)]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [[float(x) for x in row] for row in self._model.encode(texts, normalize_embeddings=True)]


class OpenAIEmbeddingProvider(EmbeddingProvider):
    mode = "real"
    provider_name = "openai-embeddings"

    def __init__(self, api_key: str, model_name: str = "text-embedding-3-small"):
        from openai import OpenAI  # type: ignore

        self._client = OpenAI(api_key=api_key)
        self._model = model_name
        self.dimension = 1536
        self.provider_name = f"openai:{model_name}"

    def embed(self, text: str) -> list[float]:
        resp = self._client.embeddings.create(input=[text], model=self._model)
        return list(resp.data[0].embedding)


@lru_cache
def get_embedding_provider() -> EmbeddingProvider:
    settings = get_settings()
    pref = settings.embedding_provider

    if pref in ("auto", "sentence_transformers"):
        try:
            provider = SentenceTransformerEmbeddingProvider(settings.embedding_model)
            integration_registry.register(
                ComponentStatus(
                    name="embeddings",
                    mode="real",
                    provider=provider.provider_name,
                    connected=True,
                    detail=f"Loaded local embedding model {settings.embedding_model}.",
                )
            )
            return provider
        except Exception as exc:
            if pref == "sentence_transformers":
                logger.warning(f"Requested sentence-transformers unavailable: {exc}")

    if pref in ("auto", "openai") and settings.openai_api_key:
        try:
            provider = OpenAIEmbeddingProvider(settings.openai_api_key)
            integration_registry.register(
                ComponentStatus(
                    name="embeddings",
                    mode="real",
                    provider=provider.provider_name,
                    connected=True,
                    detail="Connected to OpenAI Embeddings API.",
                )
            )
            return provider
        except Exception as exc:
            logger.warning(f"OpenAI embeddings unavailable: {exc}")

    provider = DeterministicHashEmbeddingProvider(dimension=settings.embedding_dimension)
    integration_registry.register(
        ComponentStatus(
            name="embeddings",
            mode="mock",
            provider=provider.provider_name,
            connected=True,
            detail="Using deterministic feature-hashing mock embeddings (no ML model loaded).",
            setup_hint="Install sentence-transformers (and PyTorch) for BAAI/bge-small-en-v1.5, or configure a backend OpenAI credential.",
        )
    )
    return provider
