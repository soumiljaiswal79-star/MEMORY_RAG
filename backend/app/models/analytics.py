import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RetrievalLog(Base):
    __tablename__ = "retrieval_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    conversation_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    expanded_queries: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    entities_detected: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    retrieved_memory_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    result_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    vector_hit_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    bm25_hit_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    graph_hit_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    succeeded: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    provider_mode: Mapped[str] = mapped_column(String(64), default="mock", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    run_mode: Mapped[str] = mapped_column(String(64), nullable=False, default="mock")
    dataset_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    metrics_vector_only: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    metrics_memoryrag: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    case_results: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
