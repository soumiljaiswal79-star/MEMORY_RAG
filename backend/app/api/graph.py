from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.envelope import error_response, ok_response
from app.database.session import get_db
from app.graph.store import get_graph_store
from app.models.memory import Memory
from app.models.user import User

router = APIRouter(prefix="/api/graph", tags=["graph"])


@router.get("")
def get_graph(
    search: str = Query(default=""),
    node_type: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    graph = get_graph_store().get_graph(db, current_user.id, search=search, node_type=node_type)
    return ok_response(data=graph)


@router.get("/entity/{entity_id}")
def get_entity(
    entity_id: str,
    hops: int = Query(default=1, ge=1, le=3),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = get_graph_store().get_entity_neighborhood(db, current_user.id, entity_id, hops=hops)
    if not data.get("node"):
        return error_response(code="NOT_FOUND", message="Graph entity not found.", status_code=404)

    mids = data.get("memory_ids", [])
    memories = []
    if mids:
        rows = db.query(Memory).filter(Memory.user_id == current_user.id, Memory.memory_id.in_(mids)).all()
        memories = [
            {
                "memory_id": m.memory_id,
                "content": m.content,
                "category": m.category,
                "status": m.status,
                "importance_score": m.importance_score,
                "created_at": m.created_at.isoformat(),
            }
            for m in rows
        ]
    data["connected_memories"] = memories
    return ok_response(data=data)
