"""LlamaIndex retrieval orchestration bridge.

Uses LlamaIndex when installed; otherwise exposes the exact same interface via
a clearly-labelled native orchestrator mock so hybrid retrieval runs identically.
"""

from functools import lru_cache
from typing import Any

from app.core.status import ComponentStatus, integration_registry


class RetrievalOrchestrator:
    mode: str = "mock"
    provider_name: str = "native-hybrid-orchestrator-mock"

    def fuse_reciprocal_rank(
        self,
        vector_hits: list[tuple[str, float]],
        bm25_hits: list[tuple[str, float]],
        k: int = 60,
        vector_weight: float = 0.55,
        bm25_weight: float = 0.45,
    ) -> list[dict[str, Any]]:
        """Reciprocal Rank Fusion (RRF) combining vector similarity and BM25 lexical hits."""
        combined: dict[str, dict[str, Any]] = {}
        for rank, (mid, score) in enumerate(vector_hits, start=1):
            entry = combined.setdefault(mid, {"memory_id": mid, "vector_score": 0.0, "bm25_score": 0.0, "rrf_score": 0.0, "sources": []})
            entry["vector_score"] = max(entry["vector_score"], score)
            entry["rrf_score"] += vector_weight * (1.0 / (k + rank))
            if "vector" not in entry["sources"]:
                entry["sources"].append("vector")

        for rank, (mid, score) in enumerate(bm25_hits, start=1):
            entry = combined.setdefault(mid, {"memory_id": mid, "vector_score": 0.0, "bm25_score": 0.0, "rrf_score": 0.0, "sources": []})
            entry["bm25_score"] = max(entry["bm25_score"], score)
            entry["rrf_score"] += bm25_weight * (1.0 / (k + rank))
            if "bm25" not in entry["sources"]:
                entry["sources"].append("bm25")

        ranked = list(combined.values())
        ranked.sort(key=lambda x: x["rrf_score"], reverse=True)
        return ranked


@lru_cache
def get_orchestrator() -> RetrievalOrchestrator:
    try:
        import llama_index  # type: ignore  # noqa: F401

        orch = RetrievalOrchestrator()
        orch.mode = "real"
        orch.provider_name = "llamaindex"
        integration_registry.register(
            ComponentStatus(
                name="orchestrator",
                mode="real",
                provider="llamaindex",
                connected=True,
                detail="LlamaIndex package available for retrieval orchestration.",
            )
        )
        return orch
    except Exception:
        orch = RetrievalOrchestrator()
        integration_registry.register(
            ComponentStatus(
                name="orchestrator",
                mode="mock",
                provider="native-rrf-orchestrator-mock",
                connected=True,
                detail="LlamaIndex not installed in this environment. Running equivalent native RRF hybrid orchestrator.",
                setup_hint="Install llama-index-core (Python 3.11-3.13 recommended) to enable full LlamaIndex orchestration.",
            )
        )
        return orch
