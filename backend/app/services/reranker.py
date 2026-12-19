import re
from abc import ABC, abstractmethod
from functools import lru_cache

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.status import ComponentStatus, integration_registry

logger = get_logger(__name__)
_WORD_RE = re.compile(r"[a-zA-Z0-9\+\#]{2,}")


class CrossEncoderReranker(ABC):
    mode: str = "mock"
    provider_name: str = "mock"

    @abstractmethod
    def score_pairs(self, query: str, documents: list[str]) -> list[float]:
        ...


class LexicalCrossEncoderMock(CrossEncoderReranker):
    """Clearly-labelled cross-encoder mock combining token overlap, bigram proximity, and entity match."""

    mode = "mock"
    provider_name = "lexical-cross-encoder-mock"

    def score_pairs(self, query: str, documents: list[str]) -> list[float]:
        q_tokens = [t.lower() for t in _WORD_RE.findall(query)]
        stop = {"the", "and", "for", "with", "that", "this", "what", "how", "let", "lets", "about", "my", "our", "you", "can", "from"}
        q_set = {t for t in q_tokens if t not in stop} or set(q_tokens)
        if not q_set:
            return [0.0 for _ in documents]

        q_bigrams = {f"{q_tokens[i]}_{q_tokens[i+1]}" for i in range(len(q_tokens) - 1)}
        scores: list[float] = []
        for doc in documents:
            d_tokens = [t.lower() for t in _WORD_RE.findall(doc)]
            d_set = set(d_tokens)
            overlap = len(q_set & d_set) / max(len(q_set), 1)
            # Substring bonus for exact short entity terms like "c++", "yolov8", "cctv"
            sub_hits = sum(1 for qt in q_set if len(qt) >= 3 and qt in doc.lower()) / max(len(q_set), 1)
            d_bigrams = {f"{d_tokens[i]}_{d_tokens[i+1]}" for i in range(len(d_tokens) - 1)}
            bi_score = len(q_bigrams & d_bigrams) / max(len(q_bigrams), 1) if q_bigrams else 0.0
            score = 0.50 * overlap + 0.30 * sub_hits + 0.20 * bi_score
            scores.append(round(min(1.0, max(0.0, score)), 4))
        return scores


class SentenceTransformerCrossEncoder(CrossEncoderReranker):
    mode = "real"
    provider_name = "sentence-transformers-cross-encoder"

    def __init__(self, model_name: str):
        from sentence_transformers import CrossEncoder  # type: ignore

        self._model = CrossEncoder(model_name)
        self.provider_name = f"cross-encoder:{model_name}"

    def score_pairs(self, query: str, documents: list[str]) -> list[float]:
        if not documents:
            return []
        raw = self._model.predict([(query, d) for d in documents])
        # Sigmoid normalize logits to [0, 1]
        import math

        return [round(1.0 / (1.0 + math.exp(-float(x))), 4) for x in raw]


@lru_cache
def get_reranker() -> CrossEncoderReranker:
    settings = get_settings()
    if settings.reranker_provider in ("auto", "cross_encoder"):
        try:
            rr = SentenceTransformerCrossEncoder(settings.reranker_model)
            integration_registry.register(
                ComponentStatus(
                    name="reranker",
                    mode="real",
                    provider=rr.provider_name,
                    connected=True,
                    detail=f"Loaded cross-encoder model {settings.reranker_model}.",
                )
            )
            return rr
        except Exception as exc:
            if settings.reranker_provider == "cross_encoder":
                logger.warning(f"Requested cross-encoder unavailable: {exc}")

    rr = LexicalCrossEncoderMock()
    integration_registry.register(
        ComponentStatus(
            name="reranker",
            mode="mock",
            provider=rr.provider_name,
            connected=True,
            detail="Using lexical-proximity cross-encoder mock reranker.",
            setup_hint="Install sentence-transformers to enable cross-encoder/ms-marco-MiniLM-L-6-v2.",
        )
    )
    return rr
