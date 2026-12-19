import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class GraphNode(Base):
    """Persistent local mirror / mock backing store for Neo4j nodes (strictly user-scoped)."""

    __tablename__ = "graph_nodes"
    __table_args__ = (UniqueConstraint("user_id", "node_key", name="uq_graph_node_user_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    node_key: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    node_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False, default="fact")
    # person | project | technology | preference | event | organization | fact | conversation
    properties: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    memory_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class GraphEdge(Base):
    """Persistent local mirror / mock backing store for Neo4j edges (strictly user-scoped)."""

    __tablename__ = "graph_edges"
    __table_args__ = (
        UniqueConstraint("user_id", "source_node_id", "target_node_id", "relation_type", name="uq_graph_edge_unique"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    source_node_id: Mapped[str] = mapped_column(String(36), ForeignKey("graph_nodes.id", ondelete="CASCADE"), index=True, nullable=False)
    target_node_id: Mapped[str] = mapped_column(String(36), ForeignKey("graph_nodes.id", ondelete="CASCADE"), index=True, nullable=False)
    relation_type: Mapped[str] = mapped_column(String(64), nullable=False, default="RELATED_TO")
    # WORKS_ON | USES | RELATED_TO | PREFERS | UPDATED_BY | DEPENDS_ON | DISCUSSED_IN
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    memory_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    properties: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
