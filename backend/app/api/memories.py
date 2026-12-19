from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.envelope import error_response, ok_response
from app.database.session import get_db
from app.graph.store import get_graph_store
from app.graph.sync import sync_memory_to_graph
from app.memory_engine.temporal import apply_temporal_and_contradiction_checks
from app.models.conversation import Conversation
from app.models.memory import Memory, MemoryHistory, MemoryRelation
from app.models.user import User
from app.retrieval.pipeline import retrieval_service
from app.schemas import MemoryCreateRequest, MemorySearchRequest, MemoryUpdateRequest
from app.services.consolidation_service import run_consolidation
from app.services.embedding_provider import get_embedding_provider
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/api/memories", tags=["memories"])


def _serialize_memory(m: Memory, conv_titles: dict[str, str]) -> dict:
    return {
        "memory_id": m.memory_id,
        "content": m.content,
        "category": m.category,
        "entities": m.entities or [],
        "importance_score": m.importance_score,
        "confidence_score": m.confidence_score,
        "statement_source": m.statement_source,
        "source_conversation_id": m.source_conversation_id,
        "source_conversation_title": conv_titles.get(m.source_conversation_id or "", "Manual / Earlier Memory")
        if m.source_conversation_id
        else "Manual Entry",
        "source_conversation_refs": m.source_conversation_refs or [],
        "status": m.status,
        "topic_key": m.topic_key,
        "superseded_by_id": m.superseded_by_id,
        "supersedes_id": m.supersedes_id,
        "access_count": m.access_count,
        "is_demo": m.is_demo,
        "created_at": m.created_at.isoformat(),
        "updated_at": m.updated_at.isoformat(),
        "extra_metadata": m.extra_metadata or {},
    }


@router.get("")
def list_memories(
    search: str = Query(default=""),
    category: str = Query(default=""),
    status_filter: str = Query(default="", alias="status"),
    min_importance: float = Query(default=0.0, ge=0.0, le=1.0),
    date_from: str = Query(default=""),
    date_to: str = Query(default=""),
    sort: str = Query(default="recency"),  # recency | importance | access
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Memory).filter(Memory.user_id == current_user.id)
    if search.strip():
        like = f"%{search.strip()}%"
        q = q.filter(Memory.content.ilike(like))
    if category.strip():
        q = q.filter(Memory.category == category.strip())
    if status_filter.strip():
        q = q.filter(Memory.status == status_filter.strip())
    if min_importance > 0:
        q = q.filter(Memory.importance_score >= min_importance)
    if date_from.strip():
        try:
            q = q.filter(Memory.created_at >= datetime.fromisoformat(date_from.strip()))
        except ValueError:
            pass
    if date_to.strip():
        try:
            q = q.filter(Memory.created_at <= datetime.fromisoformat(date_to.strip()))
        except ValueError:
            pass

    if sort == "importance":
        q = q.order_by(Memory.importance_score.desc(), Memory.updated_at.desc())
    elif sort == "access":
        q = q.order_by(Memory.access_count.desc(), Memory.updated_at.desc())
    else:
        q = q.order_by(Memory.updated_at.desc(), Memory.created_at.desc())

    rows = q.all()
    conv_titles = {
        c.id: c.title for c in db.query(Conversation.id, Conversation.title).filter(Conversation.user_id == current_user.id).all()
    }
    data = [_serialize_memory(m, conv_titles) for m in rows]
    return ok_response(data={"memories": data, "total": len(data)})


@router.post("/search")
def search_memories(
    payload: MemorySearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    res = retrieval_service.retrieve(
        db=db,
        user_id=current_user.id,
        query=payload.query,
        top_k=payload.top_k,
        similarity_threshold=payload.similarity_threshold,
        graph_hops=payload.graph_hops,
        include_historical=payload.include_historical,
        categories=payload.categories,
        log_activity=True,
    )
    db.commit()
    return ok_response(data=res)


@router.post("/consolidate")
def consolidate_memories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    summary = run_consolidation(db, current_user.id)
    db.commit()
    return ok_response(data=summary)


@router.post("")
def create_memory(
    payload: MemoryCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    embedder = get_embedding_provider()
    vector_store = get_vector_store()

    m = Memory(
        user_id=current_user.id,
        content=payload.content.strip(),
        category=payload.category,
        entities=payload.entities,
        importance_score=payload.importance_score,
        confidence_score=payload.confidence_score,
        statement_source=payload.statement_source,
        source_conversation_id=payload.source_conversation_id,
        status=payload.status,
        topic_key=payload.topic_key,
    )
    db.add(m)
    db.flush()

    vec = embedder.embed(f"{m.content} {' '.join(m.entities or [])}")
    vector_store.upsert(
        memory_id=m.memory_id,
        user_id=current_user.id,
        vector=vec,
        payload={"category": m.category, "status": m.status, "topic_key": m.topic_key},
        db=db,
    )
    db.add(
        MemoryHistory(
            memory_id=m.memory_id,
            user_id=current_user.id,
            change_type="created",
            previous_content=None,
            new_content=m.content,
            previous_status=None,
            new_status=m.status,
            note="Created via Memory Explorer API.",
        )
    )
    checks = apply_temporal_and_contradiction_checks(db, current_user.id, m, vec)
    sync_memory_to_graph(db, m)
    db.commit()
    db.refresh(m)

    conv_titles = {
        c.id: c.title for c in db.query(Conversation.id, Conversation.title).filter(Conversation.user_id == current_user.id).all()
    }
    return ok_response(
        data={"memory": _serialize_memory(m, conv_titles), "temporal_checks": checks},
        status_code=status.HTTP_201_CREATED,
    )


@router.get("/{memory_id}")
def get_memory(
    memory_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    m = db.query(Memory).filter(Memory.memory_id == memory_id, Memory.user_id == current_user.id).first()
    if not m:
        return error_response(code="NOT_FOUND", message="Memory not found.", status_code=404)

    conv_titles = {
        c.id: c.title for c in db.query(Conversation.id, Conversation.title).filter(Conversation.user_id == current_user.id).all()
    }
    history = (
        db.query(MemoryHistory)
        .filter(MemoryHistory.memory_id == memory_id, MemoryHistory.user_id == current_user.id)
        .order_by(MemoryHistory.created_at.desc())
        .all()
    )
    relations = (
        db.query(MemoryRelation)
        .filter(
            MemoryRelation.user_id == current_user.id,
            (MemoryRelation.source_memory_id == memory_id) | (MemoryRelation.target_memory_id == memory_id),
        )
        .all()
    )
    return ok_response(
        data={
            "memory": _serialize_memory(m, conv_titles),
            "history": [
                {
                    "id": h.id,
                    "change_type": h.change_type,
                    "previous_content": h.previous_content,
                    "new_content": h.new_content,
                    "previous_status": h.previous_status,
                    "new_status": h.new_status,
                    "note": h.note,
                    "created_at": h.created_at.isoformat(),
                }
                for h in history
            ],
            "relations": [
                {
                    "id": r.id,
                    "source_memory_id": r.source_memory_id,
                    "target_memory_id": r.target_memory_id,
                    "relation_type": r.relation_type,
                    "reason": r.reason,
                    "confidence": r.confidence,
                    "created_at": r.created_at.isoformat(),
                }
                for r in relations
            ],
        }
    )


@router.put("/{memory_id}")
def update_memory(
    memory_id: str,
    payload: MemoryUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    m = db.query(Memory).filter(Memory.memory_id == memory_id, Memory.user_id == current_user.id).first()
    if not m:
        return error_response(code="NOT_FOUND", message="Memory not found.", status_code=404)

    prev_content = m.content
    prev_status = m.status

    if payload.content is not None:
        m.content = payload.content.strip()
    if payload.category is not None:
        m.category = payload.category
    if payload.entities is not None:
        m.entities = payload.entities
    if payload.importance_score is not None:
        m.importance_score = payload.importance_score
    if payload.confidence_score is not None:
        m.confidence_score = payload.confidence_score
    if payload.status is not None:
        m.status = payload.status
    if payload.topic_key is not None:
        m.topic_key = payload.topic_key
    m.updated_at = datetime.now(timezone.utc)

    embedder = get_embedding_provider()
    vector_store = get_vector_store()
    vec = embedder.embed(f"{m.content} {' '.join(m.entities or [])}")
    vector_store.upsert(
        memory_id=m.memory_id,
        user_id=current_user.id,
        vector=vec,
        payload={"category": m.category, "status": m.status, "topic_key": m.topic_key},
        db=db,
    )
    sync_memory_to_graph(db, m)

    db.add(
        MemoryHistory(
            memory_id=m.memory_id,
            user_id=current_user.id,
            change_type="updated",
            previous_content=prev_content,
            new_content=m.content,
            previous_status=prev_status,
            new_status=m.status,
            note=payload.note or "Edited via Memory Explorer.",
        )
    )
    db.commit()
    db.refresh(m)

    conv_titles = {
        c.id: c.title for c in db.query(Conversation.id, Conversation.title).filter(Conversation.user_id == current_user.id).all()
    }
    return ok_response(data={"memory": _serialize_memory(m, conv_titles)})


@router.delete("/{memory_id}")
def delete_memory(
    memory_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    m = db.query(Memory).filter(Memory.memory_id == memory_id, Memory.user_id == current_user.id).first()
    if not m:
        return error_response(code="NOT_FOUND", message="Memory not found.", status_code=404)

    get_vector_store().delete(memory_id, current_user.id, db=db)
    get_graph_store().remove_memory_references(db, current_user.id, memory_id)
    db.delete(m)
    db.commit()
    return ok_response(data={"deleted_memory_id": memory_id})
