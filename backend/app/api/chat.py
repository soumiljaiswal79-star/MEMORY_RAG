import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.envelope import error_response, ok_response
from app.database.session import get_db
from app.graph.store import get_graph_store
from app.models.conversation import Conversation, Message
from app.models.memory import Memory
from app.models.user import User
from app.schemas import ChatRequest, ConversationRenameRequest
from app.services.chat_service import run_chat_turn, stream_chat_turn
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat")
def chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.stream:
        def event_gen():
            for evt in stream_chat_turn(
                db=db,
                user_id=current_user.id,
                user_message=payload.message,
                conversation_id=payload.conversation_id,
                include_historical=payload.include_historical,
            ):
                yield f"event: {evt['event']}\ndata: {json.dumps(evt['data'], default=str)}\n\n"

        return StreamingResponse(
            event_gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
        )

    result = run_chat_turn(
        db=db,
        user_id=current_user.id,
        user_message=payload.message,
        conversation_id=payload.conversation_id,
        include_historical=payload.include_historical,
    )
    return ok_response(data=result)


@router.get("/conversations")
def list_conversations(
    search: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Conversation).filter(Conversation.user_id == current_user.id)
    if search.strip():
        like = f"%{search.strip()}%"
        q = q.filter(Conversation.title.ilike(like))
    convs = q.order_by(Conversation.updated_at.desc()).all()

    # Count memories linked to each conversation
    mem_counts: dict[str, int] = {}
    for m in db.query(Memory.source_conversation_id).filter(Memory.user_id == current_user.id).all():
        if m[0]:
            mem_counts[m[0]] = mem_counts.get(m[0], 0) + 1

    data = [
        {
            "id": c.id,
            "title": c.title,
            "summary": c.summary,
            "message_count": c.message_count,
            "memory_count": mem_counts.get(c.id, 0),
            "is_demo": c.is_demo,
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
        }
        for c in convs
    ]
    return ok_response(data={"conversations": data, "total": len(data)})


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        return error_response(code="NOT_FOUND", message="Conversation not found.", status_code=404)

    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id, Message.user_id == current_user.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    memories = (
        db.query(Memory)
        .filter(Memory.source_conversation_id == conv.id, Memory.user_id == current_user.id)
        .order_by(Memory.created_at.asc())
        .all()
    )

    return ok_response(
        data={
            "conversation": {
                "id": conv.id,
                "title": conv.title,
                "summary": conv.summary,
                "message_count": conv.message_count,
                "is_demo": conv.is_demo,
                "created_at": conv.created_at.isoformat(),
                "updated_at": conv.updated_at.isoformat(),
            },
            "messages": [
                {
                    "id": msg.id,
                    "role": msg.role,
                    "content": msg.content,
                    "memories_used": msg.memories_used or [],
                    "extracted_memory_ids": msg.extracted_memory_ids or [],
                    "provider_mode": msg.provider_mode,
                    "latency_ms": msg.latency_ms,
                    "created_at": msg.created_at.isoformat(),
                }
                for msg in messages
            ],
            "extracted_memories": [
                {
                    "memory_id": m.memory_id,
                    "content": m.content,
                    "category": m.category,
                    "status": m.status,
                    "importance_score": m.importance_score,
                    "created_at": m.created_at.isoformat(),
                }
                for m in memories
            ],
        }
    )


@router.patch("/conversations/{conversation_id}")
def rename_conversation(
    conversation_id: str,
    payload: ConversationRenameRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        return error_response(code="NOT_FOUND", message="Conversation not found.", status_code=404)
    conv.title = payload.title.strip()
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    return ok_response(data={"id": conv.id, "title": conv.title, "updated_at": conv.updated_at.isoformat()})


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    cascade_memories: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        return error_response(code="NOT_FOUND", message="Conversation not found.", status_code=404)

    deleted_memory_ids: list[str] = []
    vector_store = get_vector_store()
    graph_store = get_graph_store()

    if cascade_memories:
        mems = (
            db.query(Memory)
            .filter(Memory.source_conversation_id == conv.id, Memory.user_id == current_user.id)
            .all()
        )
        for m in mems:
            deleted_memory_ids.append(m.memory_id)
            vector_store.delete(m.memory_id, current_user.id, db=db)
            graph_store.remove_memory_references(db, current_user.id, m.memory_id)
            db.delete(m)

    # Also remove conversation node if present in local graph mirror
    from app.models.graph import GraphNode

    conv_node = (
        db.query(GraphNode)
        .filter(GraphNode.user_id == current_user.id, GraphNode.node_key == f"conversation:{conv.id}")
        .first()
    )
    if conv_node:
        db.delete(conv_node)

    db.delete(conv)
    db.commit()

    return ok_response(
        data={
            "deleted_conversation_id": conversation_id,
            "deleted_memory_ids": deleted_memory_ids,
            "deleted_memories_count": len(deleted_memory_ids),
        }
    )
