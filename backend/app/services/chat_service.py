"""Chat orchestration service coordinating persistence, retrieval, generation, and extraction."""

import time
from collections.abc import Generator
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models.conversation import Conversation, Message
from app.models.settings import UserSettings
from app.retrieval.pipeline import retrieval_service
from app.services.extraction_service import extraction_service
from app.services.llm_provider import resolve_llm_provider


def _auto_title(message: str) -> str:
    clean = " ".join(message.strip().split())
    return (clean[:52] + "…") if len(clean) > 52 else (clean or "New Conversation")


def get_or_create_conversation(db: Session, user_id: str, conversation_id: str | None, first_message: str) -> Conversation:
    if conversation_id:
        conv = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user_id).first()
        if conv:
            return conv
    conv = Conversation(user_id=user_id, title=_auto_title(first_message))
    db.add(conv)
    db.flush()
    return conv


def run_chat_turn(
    db: Session,
    user_id: str,
    user_message: str,
    conversation_id: str | None = None,
    include_historical: bool = True,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    conv = get_or_create_conversation(db, user_id, conversation_id, user_message)

    # Save user message
    user_msg = Message(
        conversation_id=conv.id,
        user_id=user_id,
        role="user",
        content=user_message.strip(),
    )
    db.add(user_msg)
    db.flush()

    # Load brief recent history for generation
    recent_msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id, Message.user_id == user_id, Message.id != user_msg.id)
        .order_by(Message.created_at.desc())
        .limit(8)
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in reversed(recent_msgs)]

    # 1. Separate Retrieval Service
    retrieval = retrieval_service.retrieve(
        db=db,
        user_id=user_id,
        query=user_message,
        conversation_id=conv.id,
        include_historical=include_historical,
        log_activity=True,
    )
    memories_used = retrieval["memories"]

    # 2. LLM Response Generation
    user_cfg = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
    llm = resolve_llm_provider(
        preferred_provider=user_cfg.llm_provider if user_cfg else None,
        preferred_model=user_cfg.llm_model if user_cfg else None,
    )
    assistant_text = llm.generate_chat(user_message, memories_used, history)
    latency_ms = int((time.perf_counter() - t0) * 1000)

    # 3. Separate Automatic Memory Extraction Service (runs on user message)
    extraction = extraction_service.extract_and_store(
        db=db,
        user_id=user_id,
        user_message=user_message,
        conversation_id=conv.id,
        source_message_id=user_msg.id,
    )
    extracted_ids = [m["memory_id"] for m in extraction["extracted"]]
    user_msg.extracted_memory_ids = extracted_ids

    # Save assistant message with memory attribution
    assistant_msg = Message(
        conversation_id=conv.id,
        user_id=user_id,
        role="assistant",
        content=assistant_text,
        memories_used=memories_used,
        provider_mode=f"{llm.provider_name} ({llm.mode})",
        latency_ms=latency_ms,
    )
    db.add(assistant_msg)

    conv.message_count = (conv.message_count or 0) + 2
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(conv)
    db.refresh(assistant_msg)

    return {
        "conversation": {
            "id": conv.id,
            "title": conv.title,
            "message_count": conv.message_count,
            "updated_at": conv.updated_at.isoformat(),
        },
        "user_message": {
            "id": user_msg.id,
            "role": "user",
            "content": user_msg.content,
            "extracted_memory_ids": extracted_ids,
            "created_at": user_msg.created_at.isoformat(),
        },
        "assistant_message": {
            "id": assistant_msg.id,
            "role": "assistant",
            "content": assistant_msg.content,
            "memories_used": memories_used,
            "provider_mode": assistant_msg.provider_mode,
            "latency_ms": assistant_msg.latency_ms,
            "created_at": assistant_msg.created_at.isoformat(),
        },
        "retrieval": retrieval["stats"],
        "extraction": extraction,
        "llm_mode": llm.mode,
    }


def stream_chat_turn(
    db: Session,
    user_id: str,
    user_message: str,
    conversation_id: str | None = None,
    include_historical: bool = True,
) -> Generator[dict[str, Any], None, None]:
    t0 = time.perf_counter()
    conv = get_or_create_conversation(db, user_id, conversation_id, user_message)

    user_msg = Message(conversation_id=conv.id, user_id=user_id, role="user", content=user_message.strip())
    db.add(user_msg)
    db.flush()

    recent_msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id, Message.user_id == user_id, Message.id != user_msg.id)
        .order_by(Message.created_at.desc())
        .limit(8)
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in reversed(recent_msgs)]

    retrieval = retrieval_service.retrieve(
        db=db,
        user_id=user_id,
        query=user_message,
        conversation_id=conv.id,
        include_historical=include_historical,
        log_activity=True,
    )
    memories_used = retrieval["memories"]

    yield {
        "event": "meta",
        "data": {
            "conversation": {"id": conv.id, "title": conv.title},
            "memories_used": memories_used,
            "retrieval": retrieval["stats"],
        },
    }

    user_cfg = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
    llm = resolve_llm_provider(
        preferred_provider=user_cfg.llm_provider if user_cfg else None,
        preferred_model=user_cfg.llm_model if user_cfg else None,
    )

    full_chunks: list[str] = []
    for chunk in llm.stream_chat(user_message, memories_used, history):
        full_chunks.append(chunk)
        yield {"event": "token", "data": {"token": chunk}}

    assistant_text = "".join(full_chunks)
    latency_ms = int((time.perf_counter() - t0) * 1000)

    extraction = extraction_service.extract_and_store(
        db=db,
        user_id=user_id,
        user_message=user_message,
        conversation_id=conv.id,
        source_message_id=user_msg.id,
    )
    extracted_ids = [m["memory_id"] for m in extraction["extracted"]]
    user_msg.extracted_memory_ids = extracted_ids

    assistant_msg = Message(
        conversation_id=conv.id,
        user_id=user_id,
        role="assistant",
        content=assistant_text,
        memories_used=memories_used,
        provider_mode=f"{llm.provider_name} ({llm.mode})",
        latency_ms=latency_ms,
    )
    db.add(assistant_msg)
    conv.message_count = (conv.message_count or 0) + 2
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(assistant_msg)

    yield {
        "event": "done",
        "data": {
            "conversation": {"id": conv.id, "title": conv.title, "message_count": conv.message_count},
            "user_message_id": user_msg.id,
            "assistant_message_id": assistant_msg.id,
            "provider_mode": assistant_msg.provider_mode,
            "latency_ms": latency_ms,
            "extraction": extraction,
            "llm_mode": llm.mode,
        },
    }
