from abc import ABC, abstractmethod
from functools import lru_cache
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.status import ComponentStatus, integration_registry
from app.models.graph import GraphEdge, GraphNode

logger = get_logger(__name__)


class GraphStore(ABC):
    mode: str = "mock"
    provider_name: str = "mock"

    @abstractmethod
    def upsert_node(
        self,
        db: Session,
        user_id: str,
        node_key: str,
        label: str,
        node_type: str,
        memory_id: str | None = None,
        properties: dict[str, Any] | None = None,
    ) -> str:
        ...

    @abstractmethod
    def upsert_edge(
        self,
        db: Session,
        user_id: str,
        source_node_id: str,
        target_node_id: str,
        relation_type: str,
        memory_id: str | None = None,
        properties: dict[str, Any] | None = None,
    ) -> None:
        ...

    @abstractmethod
    def remove_memory_references(self, db: Session, user_id: str, memory_id: str) -> None:
        ...

    @abstractmethod
    def get_graph(self, db: Session, user_id: str, search: str = "", node_type: str = "") -> dict[str, Any]:
        ...

    @abstractmethod
    def get_entity_neighborhood(self, db: Session, user_id: str, node_id: str, hops: int = 1) -> dict[str, Any]:
        ...

    @abstractmethod
    def get_connected_memory_ids(self, db: Session, user_id: str, seed_memory_ids: list[str], hops: int = 1) -> list[str]:
        ...


class LocalSQLGraphStore(GraphStore):
    """Clearly-labelled persistent SQL graph mirror/mock used when Neo4j is not configured."""

    mode = "mock"
    provider_name = "sql-graph-mock"

    def upsert_node(
        self,
        db: Session,
        user_id: str,
        node_key: str,
        label: str,
        node_type: str,
        memory_id: str | None = None,
        properties: dict[str, Any] | None = None,
    ) -> str:
        norm_key = node_key.strip().lower()[:250]
        node = db.query(GraphNode).filter(GraphNode.user_id == user_id, GraphNode.node_key == norm_key).first()
        if node is None:
            node = GraphNode(
                user_id=user_id,
                node_key=norm_key,
                label=label[:250],
                node_type=node_type,
                properties=properties or {},
                memory_ids=[memory_id] if memory_id else [],
            )
            db.add(node)
            db.flush()
        else:
            if memory_id and memory_id not in (node.memory_ids or []):
                node.memory_ids = [*(node.memory_ids or []), memory_id]
            if properties:
                merged = dict(node.properties or {})
                merged.update(properties)
                node.properties = merged
            db.flush()
        return node.id

    def upsert_edge(
        self,
        db: Session,
        user_id: str,
        source_node_id: str,
        target_node_id: str,
        relation_type: str,
        memory_id: str | None = None,
        properties: dict[str, Any] | None = None,
    ) -> None:
        if source_node_id == target_node_id:
            return
        edge = (
            db.query(GraphEdge)
            .filter(
                GraphEdge.user_id == user_id,
                GraphEdge.source_node_id == source_node_id,
                GraphEdge.target_node_id == target_node_id,
                GraphEdge.relation_type == relation_type,
            )
            .first()
        )
        if edge is None:
            edge = GraphEdge(
                user_id=user_id,
                source_node_id=source_node_id,
                target_node_id=target_node_id,
                relation_type=relation_type,
                weight=1.0,
                memory_ids=[memory_id] if memory_id else [],
                properties=properties or {},
            )
            db.add(edge)
        else:
            edge.weight = round(float(edge.weight) + 0.25, 2)
            if memory_id and memory_id not in (edge.memory_ids or []):
                edge.memory_ids = [*(edge.memory_ids or []), memory_id]
            if properties:
                merged = dict(edge.properties or {})
                merged.update(properties)
                edge.properties = merged
        db.flush()

    def remove_memory_references(self, db: Session, user_id: str, memory_id: str) -> None:
        # Remove memory_id from edges; drop orphaned edges
        edges = db.query(GraphEdge).filter(GraphEdge.user_id == user_id).all()
        for edge in edges:
            mids = list(edge.memory_ids or [])
            if memory_id in mids:
                mids = [m for m in mids if m != memory_id]
                if not mids:
                    db.delete(edge)
                else:
                    edge.memory_ids = mids

        db.flush()
        nodes = db.query(GraphNode).filter(GraphNode.user_id == user_id).all()
        for node in nodes:
            mids = list(node.memory_ids or [])
            if memory_id in mids:
                mids = [m for m in mids if m != memory_id]
                node.memory_ids = mids
                if not mids:
                    # Only delete if no remaining edges attach
                    has_edge = (
                        db.query(GraphEdge)
                        .filter(
                            GraphEdge.user_id == user_id,
                            (GraphEdge.source_node_id == node.id) | (GraphEdge.target_node_id == node.id),
                        )
                        .first()
                    )
                    if has_edge is None:
                        db.delete(node)
        db.flush()

    def get_graph(self, db: Session, user_id: str, search: str = "", node_type: str = "") -> dict[str, Any]:
        q = db.query(GraphNode).filter(GraphNode.user_id == user_id)
        if node_type:
            q = q.filter(GraphNode.node_type == node_type)
        nodes = q.all()
        if search:
            s = search.lower()
            matched_ids = {n.id for n in nodes if s in n.label.lower() or s in n.node_type.lower()}
            # Include direct neighbors of matched nodes for context
            all_edges = db.query(GraphEdge).filter(GraphEdge.user_id == user_id).all()
            neighbor_ids = set(matched_ids)
            for e in all_edges:
                if e.source_node_id in matched_ids:
                    neighbor_ids.add(e.target_node_id)
                if e.target_node_id in matched_ids:
                    neighbor_ids.add(e.source_node_id)
            nodes = db.query(GraphNode).filter(GraphNode.user_id == user_id, GraphNode.id.in_(neighbor_ids)).all()

        node_ids = {n.id for n in nodes}
        edges = [
            e
            for e in db.query(GraphEdge).filter(GraphEdge.user_id == user_id).all()
            if e.source_node_id in node_ids and e.target_node_id in node_ids
        ]
        return {
            "nodes": [
                {
                    "id": n.id,
                    "node_key": n.node_key,
                    "label": n.label,
                    "node_type": n.node_type,
                    "memory_count": len(n.memory_ids or []),
                    "memory_ids": n.memory_ids or [],
                    "properties": n.properties or {},
                }
                for n in nodes
            ],
            "edges": [
                {
                    "id": e.id,
                    "source": e.source_node_id,
                    "target": e.target_node_id,
                    "relation_type": e.relation_type,
                    "weight": e.weight,
                    "memory_ids": e.memory_ids or [],
                    "properties": e.properties or {},
                }
                for e in edges
            ],
            "provider_mode": self.mode,
            "provider": self.provider_name,
        }

    def get_entity_neighborhood(self, db: Session, user_id: str, node_id: str, hops: int = 1) -> dict[str, Any]:
        node = db.query(GraphNode).filter(GraphNode.user_id == user_id, GraphNode.id == node_id).first()
        if not node:
            return {"node": None, "neighbors": [], "edges": [], "memory_ids": []}

        all_edges = db.query(GraphEdge).filter(GraphEdge.user_id == user_id).all()
        visited = {node_id}
        frontier = {node_id}
        collected_edges: list[GraphEdge] = []
        edge_ids: set[str] = set()

        for _ in range(max(1, hops)):
            next_frontier: set[str] = set()
            for e in all_edges:
                if e.source_node_id in frontier or e.target_node_id in frontier:
                    if e.id not in edge_ids:
                        collected_edges.append(e)
                        edge_ids.add(e.id)
                    if e.source_node_id not in visited:
                        next_frontier.add(e.source_node_id)
                        visited.add(e.source_node_id)
                    if e.target_node_id not in visited:
                        next_frontier.add(e.target_node_id)
                        visited.add(e.target_node_id)
            frontier = next_frontier

        neighbor_nodes = db.query(GraphNode).filter(GraphNode.user_id == user_id, GraphNode.id.in_(visited)).all()
        memory_ids: set[str] = set(node.memory_ids or [])
        for e in collected_edges:
            memory_ids.update(e.memory_ids or [])

        return {
            "node": {
                "id": node.id,
                "node_key": node.node_key,
                "label": node.label,
                "node_type": node.node_type,
                "memory_ids": node.memory_ids or [],
                "properties": node.properties or {},
            },
            "neighbors": [
                {
                    "id": n.id,
                    "label": n.label,
                    "node_type": n.node_type,
                    "memory_count": len(n.memory_ids or []),
                    "memory_ids": n.memory_ids or [],
                }
                for n in neighbor_nodes
                if n.id != node_id
            ],
            "edges": [
                {
                    "id": e.id,
                    "source": e.source_node_id,
                    "target": e.target_node_id,
                    "relation_type": e.relation_type,
                    "weight": e.weight,
                    "memory_ids": e.memory_ids or [],
                }
                for e in collected_edges
            ],
            "memory_ids": list(memory_ids),
            "provider_mode": self.mode,
        }

    def get_connected_memory_ids(self, db: Session, user_id: str, seed_memory_ids: list[str], hops: int = 1) -> list[str]:
        if not seed_memory_ids or hops <= 0:
            return []
        seed_set = set(seed_memory_ids)
        nodes = db.query(GraphNode).filter(GraphNode.user_id == user_id).all()
        seed_node_ids = {n.id for n in nodes if seed_set.intersection(n.memory_ids or [])}
        if not seed_node_ids:
            return []

        edges = db.query(GraphEdge).filter(GraphEdge.user_id == user_id).all()
        visited = set(seed_node_ids)
        frontier = set(seed_node_ids)
        for _ in range(hops):
            nxt: set[str] = set()
            for e in edges:
                if e.source_node_id in frontier and e.target_node_id not in visited:
                    nxt.add(e.target_node_id)
                    visited.add(e.target_node_id)
                elif e.target_node_id in frontier and e.source_node_id not in visited:
                    nxt.add(e.source_node_id)
                    visited.add(e.source_node_id)
            frontier = nxt

        connected: set[str] = set()
        for n in nodes:
            if n.id in visited:
                for mid in n.memory_ids or []:
                    if mid not in seed_set:
                        connected.add(mid)
        return list(connected)


class Neo4jGraphStore(LocalSQLGraphStore):
    """Real Neo4j-synced graph store. Mirrors to SQL table for fast React Flow snapshots and fallback integrity."""

    mode = "real"
    provider_name = "neo4j"

    def __init__(self, uri: str, user: str, password: str):
        from neo4j import GraphDatabase  # type: ignore

        self._driver = GraphDatabase.driver(uri, auth=(user, password))
        self._driver.verify_connectivity()
        self.provider_name = f"neo4j:{uri}"

    def upsert_node(
        self,
        db: Session,
        user_id: str,
        node_key: str,
        label: str,
        node_type: str,
        memory_id: str | None = None,
        properties: dict[str, Any] | None = None,
    ) -> str:
        node_id = super().upsert_node(db, user_id, node_key, label, node_type, memory_id, properties)
        try:
            with self._driver.session() as session:
                session.run(
                    """
                    MERGE (n:Entity {user_id: $user_id, node_key: $node_key})
                    SET n.id = $node_id, n.label = $label, n.node_type = $node_type
                    """,
                    user_id=user_id,
                    node_key=node_key.strip().lower()[:250],
                    node_id=node_id,
                    label=label[:250],
                    node_type=node_type,
                )
        except Exception as exc:
            logger.warning(f"Neo4j upsert_node failed: {exc}")
        return node_id

    def upsert_edge(
        self,
        db: Session,
        user_id: str,
        source_node_id: str,
        target_node_id: str,
        relation_type: str,
        memory_id: str | None = None,
        properties: dict[str, Any] | None = None,
    ) -> None:
        super().upsert_edge(db, user_id, source_node_id, target_node_id, relation_type, memory_id, properties)
        rel = "".join(c for c in relation_type.upper() if c.isalnum() or c == "_") or "RELATED_TO"
        try:
            with self._driver.session() as session:
                session.run(
                    f"""
                    MATCH (a:Entity {{user_id: $user_id, id: $src}}), (b:Entity {{user_id: $user_id, id: $dst}})
                    MERGE (a)-[r:{rel}]->(b)
                    SET r.memory_id = coalesce($memory_id, r.memory_id)
                    """,
                    user_id=user_id,
                    src=source_node_id,
                    dst=target_node_id,
                    memory_id=memory_id,
                )
        except Exception as exc:
            logger.warning(f"Neo4j upsert_edge failed: {exc}")


@lru_cache
def get_graph_store() -> GraphStore:
    settings = get_settings()
    if settings.neo4j_uri and settings.neo4j_password:
        try:
            store = Neo4jGraphStore(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)
            integration_registry.register(
                ComponentStatus(
                    name="graph_store",
                    mode="real",
                    provider=store.provider_name,
                    connected=True,
                    detail=f"Connected to Neo4j at {settings.neo4j_uri}.",
                )
            )
            return store
        except Exception as exc:
            logger.warning(f"Neo4j unavailable ({settings.neo4j_uri}): {exc}")

    store = LocalSQLGraphStore()
    integration_registry.register(
        ComponentStatus(
            name="graph_store",
            mode="mock",
            provider=store.provider_name,
            connected=True,
            detail="Neo4j not configured or unreachable. Using persistent SQL graph store mock.",
            setup_hint="Start Neo4j via Docker Compose and set NEO4J_URI=bolt://localhost:7687, NEO4J_USER=neo4j, NEO4J_PASSWORD=...",
        )
    )
    return store
