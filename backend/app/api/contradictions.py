from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.envelope import error_response, ok_response
from app.database.session import get_db
from app.memory_engine.temporal import resolve_contradiction
from app.models.memory import Contradiction, Memory
from app.models.user import User
from app.schemas import ContradictionResolveRequest

router = APIRouter(prefix="/api/contradictions", tags=["contradictions"])


@router.get("")
def list_contradictions(
    status_filter: str = Query(default="", alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Contradiction).filter(Contradiction.user_id == current_user.id)
    if status_filter.strip():
        q = q.filter(Contradiction.status == status_filter.strip())
    rows = q.order_by(Contradiction.created_at.desc()).all()

    mids = {r.existing_memory_id for r in rows} | {r.new_memory_id for r in rows}
    mem_map = {}
    if mids:
        for m in db.query(Memory).filter(Memory.user_id == current_user.id, Memory.memory_id.in_(mids)).all():
            mem_map[m.memory_id] = {
                "memory_id": m.memory_id,
                "content": m.content,
                "category": m.category,
                "status": m.status,
                "entities": m.entities or [],
                "created_at": m.created_at.isoformat(),
            }

    data = [
        {
            "id": r.id,
            "classification": r.classification,
            "reason": r.reason,
            "confidence": r.confidence,
            "status": r.status,
            "resolution_note": r.resolution_note,
            "existing_memory": mem_map.get(r.existing_memory_id),
            "new_memory": mem_map.get(r.new_memory_id),
            "created_at": r.created_at.isoformat(),
            "resolved_at": r.resolved_at.isoformat() if r.resolved_at else None,
        }
        for r in rows
    ]
    return ok_response(data={"contradictions": data, "total": len(data)})


@router.post("/{contradiction_id}/resolve")
def resolve(
    contradiction_id: str,
    payload: ContradictionResolveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    updated = resolve_contradiction(
        db=db,
        user_id=current_user.id,
        contradiction_id=contradiction_id,
        action=payload.action,
        note=payload.note,
        manual_content=payload.manual_content,
    )
    if not updated:
        return error_response(code="NOT_FOUND", message="Contradiction not found.", status_code=404)
    db.commit()
    db.refresh(updated)
    return ok_response(
        data={
            "id": updated.id,
            "status": updated.status,
            "resolution_note": updated.resolution_note,
            "resolved_at": updated.resolved_at.isoformat() if updated.resolved_at else None,
        }
    )
