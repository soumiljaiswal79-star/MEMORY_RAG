from abc import ABC, abstractmethod
from functools import lru_cache
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.status import ComponentStatus, integration_registry
from app.models.memory import Memory
from app.services.embedding_provider import cosine_similarity

logger = get_logger(__name__)


class VectorStore(ABC):
    mode: str = "mock"
    provider_name: str = "mock"

    @abstractmethod
    def upsert(self, memory_id: str, user_id: str, vector: list[float], payload: dict[str, Any], db: Session | None = None) -> None:
        ...

    @abstractmethod
    def delete(self, memory_id: str, user_id: str, db: Session | None = None) -> None:
        ...

    @abstractmethod
    def search(
        self,
        user_id: str,
        query_vector: list[float],
        top_k: int = 10,
        include_historical: bool = True,
        categories: list[str] | None = None,
        db: Session | None = None,
    ) -> list[tuple[str, float]]:
        ...


class LocalSQLVectorStore(VectorStore):
    """Clearly-labelled mock vector store persisting vectors in SQL `memories.embedding_json` with cosine scan."""

    mode = "mock"
    provider_name = "sql-cosine-vector-mock"

    def upsert(self, memory_id: str, user_id: str, vector: list[float], payload: dict[str, Any], db: Session | None = None) -> None:
        if db is None:
            return
        mem = db.query(Memory).filter(Memory.memory_id == memory_id, Memory.user_id == user_id).first()
        if mem:
            mem.embedding_json = vector
            db.flush()

    def delete(self, memory_id: str, user_id: str, db: Session | None = None) -> None:
        # Deletion is handled directly by SQL memory deletion cascade.
        return

    def search(
        self,
        user_id: str,
        query_vector: list[float],
        top_k: int = 10,
        include_historical: bool = True,
        categories: list[str] | None = None,
        db: Session | None = None,
    ) -> list[tuple[str, float]]:
        if db is None:
            return []
        q = db.query(Memory).filter(Memory.user_id == user_id)
        if not include_historical:
            q = q.filter(Memory.status.in_(["current", "temporary"]))
        if categories:
            q = q.filter(Memory.category.in_(categories))
        rows = q.all()
        scored: list[tuple[str, float]] = []
        for m in rows:
            if m.embedding_json:
                sim = cosine_similarity(query_vector, m.embedding_json)
                scored.append((m.memory_id, round(sim, 4)))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]


class QdrantVectorStore(VectorStore):
    """Real Qdrant vector store with strict user_id payload filtering."""

    mode = "real"
    provider_name = "qdrant"

    def __init__(self, url: str, api_key: str, collection: str, dimension: int):
        from qdrant_client import QdrantClient  # type: ignore
        from qdrant_client.models import Distance, VectorParams  # type: ignore

        self._client = QdrantClient(url=url, api_key=api_key or None, timeout=5)
        self._collection = collection
        existing = [c.name for c in self._client.get_collections().collections]
        if collection not in existing:
            self._client.create_collection(
                collection_name=collection,
                vectors_config=VectorParams(size=dimension, distance=Distance.COSINE),
            )
        self.provider_name = f"qdrant:{collection}"

    def upsert(self, memory_id: str, user_id: str, vector: list[float], payload: dict[str, Any], db: Session | None = None) -> None:
        from qdrant_client.models import PointStruct  # type: ignore

        point_payload = {**payload, "user_id": user_id, "memory_id": memory_id}
        self._client.upsert(
            collection_name=self._collection,
            points=[PointStruct(id=memory_id, vector=vector, payload=point_payload)],
        )
        # Also keep SQL mirror in sync for fallback/evaluation transparency
        if db is not None:
            mem = db.query(Memory).filter(Memory.memory_id == memory_id, Memory.user_id == user_id).first()
            if mem:
                mem.embedding_json = vector
                db.flush()

    def delete(self, memory_id: str, user_id: str, db: Session | None = None) -> None:
        from qdrant_client.models import PointIdsList  # type: ignore

        self._client.delete(
            collection_name=self._collection,
            points_selector=PointIdsList(points=[memory_id]),
        )

    def search(
        self,
        user_id: str,
        query_vector: list[float],
        top_k: int = 10,
        include_historical: bool = True,
        categories: list[str] | None = None,
        db: Session | None = None,
    ) -> list[tuple[str, float]]:
        from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue  # type: ignore

        must = [FieldCondition(key="user_id", match=MatchValue(value=user_id))]
        if not include_historical:
            must.append(FieldCondition(key="status", match=MatchAny(any=["current", "temporary"])))
        if categories:
            must.append(FieldCondition(key="category", match=MatchAny(any=categories)))

        results = self._client.search(
            collection_name=self._collection,
            query_vector=query_vector,
            query_filter=Filter(must=must),
            limit=top_k,
        )
        return [(str(r.id), round(float(r.score), 4)) for r in results]


@lru_cache
def get_vector_store() -> VectorStore:
    settings = get_settings()
    if settings.qdrant_url:
        try:
            store = QdrantVectorStore(
                url=settings.qdrant_url,
                api_key=settings.qdrant_api_key,
                collection=settings.qdrant_collection,
                dimension=settings.embedding_dimension,
            )
            integration_registry.register(
                ComponentStatus(
                    name="vector_store",
                    mode="real",
                    provider=store.provider_name,
                    connected=True,
                    detail=f"Connected to Qdrant at {settings.qdrant_url}.",
                )
            )
            return store
        except Exception as exc:
            logger.warning(f"Qdrant unavailable ({settings.qdrant_url}): {exc}")

    store = LocalSQLVectorStore()
    integration_registry.register(
        ComponentStatus(
            name="vector_store",
            mode="mock",
            provider=store.provider_name,
            connected=True,
            detail="Qdrant not configured or unreachable. Using SQL-backed cosine similarity vector mock.",
            setup_hint="Start Qdrant via Docker Compose and set QDRANT_URL=http://localhost:6333.",
        )
    )
    return store
