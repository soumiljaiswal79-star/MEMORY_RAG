import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserSettings(Base):
    __tablename__ = "user_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False)
    llm_provider: Mapped[str] = mapped_column(String(32), default="auto", nullable=False)
    llm_model: Mapped[str] = mapped_column(String(128), default="auto", nullable=False)
    top_k: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    similarity_threshold: Mapped[float] = mapped_column(Float, default=0.15, nullable=False)
    graph_hops: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    extraction_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    importance_threshold: Mapped[float] = mapped_column(Float, default=0.35, nullable=False)
    temporal_detection_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    contradiction_detection_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_consolidate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
