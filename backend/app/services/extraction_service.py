"""Separate Automatic Memory Extraction Service.

Runs after user messages to extract durable long-term memories using structured
Pydantic-validated output, scores importance, embeds & stores vectors, runs
temporal/contradiction checks, and updates the knowledge graph.
"""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.graph.sync import sync_memory_to_graph
from app.memory_engine.importance import compute_importance_score
from app.memory_engine.temporal import apply_temporal_and_contradiction_checks
from app.models.conversation import Conversation
from app.models.memory import Memory, MemoryHistory
from app.models.settings import UserSettings
from app.services.embedding_provider import get_embedding_provider
from app.services.llm_provider import resolve_llm_provider
from app.services.vector_store import get_vector_store


class ExtractionService:
    def extract_and_store(
        self,
        db: Session,
        user_id: str,
        user_message: str,
        conversation_id: str | None = None,
        source_message_id: str | None = None,
        is_demo: bool = False,
    ) -> dict[str, Any]:
        settings = get_settings()
        user_cfg = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()

        if user_cfg and not user_cfg.extraction_enabled:
            return {"extracted": [], "superseded_ids": [], "contradiction_ids": [], "skipped_reason": "extraction_disabled"}

        importance_cutoff = user_cfg.importance_threshold if user_cfg else settings.default_importance_threshold
        enable_temporal = user_cfg.temporal_detection_enabled if user_cfg else True
        enable_contradiction = user_cfg.contradiction_detection_enabled if user_cfg else True

        llm = resolve_llm_provider(
            preferred_provider=user_cfg.llm_provider if user_cfg else None,
            preferred_model=user_cfg.llm_model if user_cfg else None,
        )
        embedder = get_embedding_provider()
        vector_store = get_vector_store()

        candidates = llm.extract_memories(user_message)
        if not candidates:
            return {"extracted": [], "superseded_ids": [], "contradiction_ids": [], "provider_mode": llm.mode}

        conv_title = None
        if conversation_id:
            conv = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user_id).first()
            conv_title = conv.title if conv else None

        existing_all = db.query(Memory).filter(Memory.user_id == user_id).all()
        stored_memories: list[Memory] = []
        superseded_ids: list[str] = []
        contradiction_ids: list[str] = []

        for cand in candidates:
            # Estimate repeated mentions by entity overlap across existing memories
            ent_set = {e.lower() for e in cand.entities}
            mention_count = 0
            if ent_set:
                for em in existing_all:
                    if ent_set.intersection(e.lower() for e in (em.entities or [])):
                        mention_count += 1

            final_importance = compute_importance_score(cand, existing_mention_count=mention_count)
            if final_importance < importance_cutoff and not cand.is_explicit_remember:
                continue

            # Skip exact duplicate content from the same user
            norm_content = cand.content.strip().lower()
            if any(em.content.strip().lower() == norm_content and em.status == "current" for em in existing_all):
                continue

            ref_entry = (
                [{"conversation_id": conversation_id, "title": conv_title or "Conversation", "timestamp": datetime.now(timezone.utc).isoformat()}]
                if conversation_id
                else []
            )

            mem = Memory(
                user_id=user_id,
                content=cand.content.strip(),
                category=cand.category,
                entities=cand.entities,
                importance_score=final_importance,
                confidence_score=cand.confidence_score,
                statement_source=cand.statement_source,
                source_conversation_id=conversation_id,
                source_message_id=source_message_id,
                source_conversation_refs=ref_entry,
                status=cand.status,
                topic_key=cand.topic_key,
                is_demo=is_demo,
                extra_metadata={"extraction_provider": llm.provider_name, "extraction_mode": llm.mode},
            )
            db.add(mem)
            db.flush()

            # Embed and upsert into vector store (Qdrant or labelled SQL mock)
            vec = embedder.embed(f"{mem.content} {' '.join(mem.entities or [])}")
            vector_store.upsert(
                memory_id=mem.memory_id,
                user_id=user_id,
                vector=vec,
                payload={
                    "category": mem.category,
                    "status": mem.status,
                    "topic_key": mem.topic_key,
                    "entities": mem.entities,
                    "importance_score": mem.importance_score,
                },
                db=db,
            )

            db.add(
                MemoryHistory(
                    memory_id=mem.memory_id,
                    user_id=user_id,
                    change_type="created",
                    previous_content=None,
                    new_content=mem.content,
                    previous_status=None,
                    new_status=mem.status,
                    note=f"Extracted automatically ({llm.mode} mode: {llm.model_name}).",
                )
            )

            # Temporal & contradiction checks against existing memories
            checks = apply_temporal_and_contradiction_checks(
                db=db,
                user_id=user_id,
                new_memory=mem,
                new_vector=vec,
                enable_temporal=enable_temporal,
                enable_contradiction=enable_contradiction,
            )
            superseded_ids.extend(checks["superseded_ids"])
            contradiction_ids.extend(checks["contradiction_ids"])

            # Graph sync
            sync_memory_to_graph(db, mem, entity_details=[d.model_dump() for d in cand.entity_details])

            stored_memories.append(mem)
            existing_all.append(mem)

        db.flush()
        return {
            "extracted": [
                {
                    "memory_id": m.memory_id,
                    "content": m.content,
                    "category": m.category,
                    "entities": m.entities,
                    "importance_score": m.importance_score,
                    "confidence_score": m.confidence_score,
                    "statement_source": m.statement_source,
                    "status": m.status,
                    "created_at": m.created_at.isoformat(),
                }
                for m in stored_memories
            ],
            "superseded_ids": superseded_ids,
            "contradiction_ids": contradiction_ids,
            "provider_mode": llm.mode,
        }


extraction_service = ExtractionService()
