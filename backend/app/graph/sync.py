from sqlalchemy.orm import Session

from app.graph.store import get_graph_store
from app.models.conversation import Conversation
from app.models.memory import Memory


_TECH_SET = {
    "yolov8", "yolov9", "yolo", "opencv", "pytorch", "tensorflow", "fastapi", "flask", "django",
    "react", "vite", "typescript", "javascript", "tailwind css", "tailwind", "next.js", "node.js",
    "python", "java", "c++", "rust", "go", "postgresql", "postgres", "mysql", "sqlite", "mongodb",
    "qdrant", "neo4j", "redis", "docker compose", "docker", "kubernetes", "aws", "gcp", "azure",
    "llamaindex", "langchain", "sentence transformers", "bge", "gemini", "openai", "sqlalchemy",
    "alembic", "pydantic", "recharts", "react flow", "framer motion", "git", "linux", "kafka", "rtsp",
}


def infer_node_type(entity: str, memory_category: str) -> str:
    low = entity.lower()
    if low in _TECH_SET:
        return "technology"
    if any(k in low for k in ["project", "cctv", "analytics", "platform", "system", "app", "dashboard", "pipeline", "engine"]):
        return "project"
    if any(k in low for k in ["inc", "corp", "labs", "university", "google", "openai", "microsoft", "team", "org"]):
        return "organization"
    if any(k in low for k in ["conference", "hackathon", "meeting", "deadline", "exam", "interview", "summit"]):
        return "event"
    if memory_category == "preference":
        return "preference"
    if memory_category == "relationship":
        return "person"
    if memory_category == "event":
        return "event"
    return "fact"


def infer_relation(source_type: str, target_type: str, category: str) -> str:
    if target_type == "project":
        return "WORKS_ON"
    if target_type == "technology":
        return "PREFERS" if category == "preference" else "USES"
    if source_type == "project" and target_type == "technology":
        return "DEPENDS_ON"
    if category == "preference":
        return "PREFERS"
    return "RELATED_TO"


def sync_memory_to_graph(db: Session, memory: Memory, entity_details: list[dict] | None = None) -> None:
    store = get_graph_store()
    user_id = memory.user_id

    # User root node
    user_node_id = store.upsert_node(
        db,
        user_id=user_id,
        node_key=f"user:{user_id}",
        label="User",
        node_type="person",
        memory_id=memory.memory_id,
        properties={"role": "owner"},
    )

    detail_map = {d["name"].lower(): d for d in (entity_details or []) if isinstance(d, dict) and d.get("name")}
    entity_node_ids: list[tuple[str, str]] = []

    for entity in memory.entities or []:
        if not entity or len(entity.strip()) < 2:
            continue
        ent_clean = entity.strip()
        detail = detail_map.get(ent_clean.lower(), {})
        node_type = detail.get("entity_type") or infer_node_type(ent_clean, memory.category)
        if node_type not in {"person", "project", "technology", "preference", "event", "organization", "fact"}:
            node_type = "fact"
        nid = store.upsert_node(
            db,
            user_id=user_id,
            node_key=f"{node_type}:{ent_clean.lower()}",
            label=ent_clean,
            node_type=node_type,
            memory_id=memory.memory_id,
            properties={"category": memory.category},
        )
        rel = detail.get("relation") or infer_relation("person", node_type, memory.category)
        if rel not in {"WORKS_ON", "USES", "RELATED_TO", "PREFERS", "UPDATED_BY", "DEPENDS_ON", "DISCUSSED_IN"}:
            rel = infer_relation("person", node_type, memory.category)
        store.upsert_edge(db, user_id, user_node_id, nid, rel, memory_id=memory.memory_id)
        entity_node_ids.append((nid, node_type))

    # Connect projects to technologies mentioned in the same memory
    projects = [nid for nid, ntype in entity_node_ids if ntype == "project"]
    techs = [nid for nid, ntype in entity_node_ids if ntype == "technology"]
    for pid in projects:
        for tid in techs:
            store.upsert_edge(db, user_id, pid, tid, "DEPENDS_ON", memory_id=memory.memory_id)

    # Co-mention edges for other pairs
    if not projects and len(entity_node_ids) >= 2:
        for i in range(len(entity_node_ids) - 1):
            store.upsert_edge(
                db, user_id, entity_node_ids[i][0], entity_node_ids[i + 1][0], "RELATED_TO", memory_id=memory.memory_id
            )

    # Connect to originating conversation node
    if memory.source_conversation_id:
        conv = (
            db.query(Conversation)
            .filter(Conversation.id == memory.source_conversation_id, Conversation.user_id == user_id)
            .first()
        )
        conv_title = conv.title if conv else "Conversation"
        conv_nid = store.upsert_node(
            db,
            user_id=user_id,
            node_key=f"conversation:{memory.source_conversation_id}",
            label=conv_title[:48],
            node_type="event",
            memory_id=memory.memory_id,
            properties={"conversation_id": memory.source_conversation_id, "kind": "conversation"},
        )
        for nid, _ in entity_node_ids[:4]:
            store.upsert_edge(db, user_id, nid, conv_nid, "DISCUSSED_IN", memory_id=memory.memory_id)


def link_temporal_update_in_graph(db: Session, old_memory: Memory, new_memory: Memory) -> None:
    store = get_graph_store()
    user_id = old_memory.user_id
    old_entities = set(e.lower() for e in (old_memory.entities or []))
    new_entities = set(e.lower() for e in (new_memory.entities or []))
    if not old_entities or not new_entities:
        return

    from app.models.graph import GraphNode

    old_nodes = db.query(GraphNode).filter(GraphNode.user_id == user_id).all()
    old_ids = [n.id for n in old_nodes if n.label.lower() in old_entities and n.label.lower() not in new_entities]
    new_ids = [n.id for n in old_nodes if n.label.lower() in new_entities and n.label.lower() not in old_entities]
    for oid in old_ids[:2]:
        for nid in new_ids[:2]:
            store.upsert_edge(db, user_id, oid, nid, "UPDATED_BY", memory_id=new_memory.memory_id)
