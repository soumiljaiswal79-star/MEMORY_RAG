"""Memory Consolidation Service.

Safely identifies duplicates and closely related redundant memories:
- NEVER merges solely because embeddings are similar.
- Requires matching category, compatible temporal status, and high entity/lexical overlap.
- Preserves original source references and marks redundant copies as `historical`
  (never discards important historical information).
"""

import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models.memory import Memory, MemoryHistory, MemoryRelation
from app.services.embedding_provider import cosine_similarity

_STOP = {"the", "and", "for", "with", "that", "this", "from", "user", "using", "use", "are", "was", "have", "been"}


def _toks(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9\+\#]{2,}", text.lower()) if t not in _STOP}


def run_consolidation(db: Session, user_id: str) -> dict[str, Any]:
    memories = (
        db.query(Memory)
        .filter(Memory.user_id == user_id, Memory.status == "current")
        .order_by(Memory.importance_score.desc(), Memory.created_at.asc())
        .all()
    )

    merged_pairs: list[dict[str, Any]] = []
    flagged_expired: list[str] = []
    already_merged: set[str] = set()

    for i in range(len(memories)):
        primary = memories[i]
        if primary.memory_id in already_merged:
            continue
        p_toks = _toks(primary.content)
        p_ents = {e.lower() for e in (primary.entities or [])}

        for j in range(i + 1, len(memories)):
            cand = memories[j]
            if cand.memory_id in already_merged:
                continue
            # Never merge across different categories or topic keys
            if primary.category != cand.category:
                continue
            if primary.topic_key and cand.topic_key and primary.topic_key != cand.topic_key:
                continue

            c_toks = _toks(cand.content)
            c_ents = {e.lower() for e in (cand.entities or [])}
            cos = cosine_similarity(primary.embedding_json or [], cand.embedding_json or [])
            jaccard = len(p_toks & c_toks) / max(len(p_toks | c_toks), 1)
            ent_overlap = (len(p_ents & c_ents) / max(len(p_ents | c_ents), 1)) if (p_ents and c_ents) else 0.0

            # Multi-signal safety gate: embedding similarity alone is NOT enough!
            is_true_duplicate = (
                (jaccard >= 0.65 and ent_overlap >= 0.5)
                or (cos >= 0.88 and jaccard >= 0.52 and ent_overlap >= 0.5)
            )
            if not is_true_duplicate:
                continue

            # Preserve source references from cand onto primary
            refs = list(primary.source_conversation_refs or [])
            existing_ref_ids = {r.get("conversation_id") for r in refs}
            for r in (cand.source_conversation_refs or []):
                if r.get("conversation_id") not in existing_ref_ids:
                    refs.append(r)
            if cand.source_conversation_id and cand.source_conversation_id not in existing_ref_ids:
                refs.append({"conversation_id": cand.source_conversation_id, "timestamp": cand.created_at.isoformat()})
            primary.source_conversation_refs = refs

            # Merge unique entities and boost confidence/importance modestly
            merged_ents = list(primary.entities or [])
            seen_ents = {e.lower() for e in merged_ents}
            for e in (cand.entities or []):
                if e.lower() not in seen_ents:
                    merged_ents.append(e)
                    seen_ents.add(e.lower())
            primary.entities = merged_ents
            primary.importance_score = round(min(0.99, max(primary.importance_score, cand.importance_score) + 0.03), 3)
            primary.access_count = (primary.access_count or 0) + (cand.access_count or 0)

            # Archive candidate as historical (preserving history, never deleting)
            prev_status = cand.status
            cand.status = "historical"
            cand.superseded_by_id = primary.memory_id
            already_merged.add(cand.memory_id)

            db.add(
                MemoryHistory(
                    memory_id=cand.memory_id,
                    user_id=user_id,
                    change_type="consolidated",
                    previous_content=cand.content,
                    new_content=primary.content,
                    previous_status=prev_status,
                    new_status="historical",
                    note=f"Consolidated into primary memory {primary.memory_id} (jaccard={jaccard:.2f}, cos={cos:.2f}, entity_overlap={ent_overlap:.2f}).",
                )
            )
            db.add(
                MemoryRelation(
                    user_id=user_id,
                    source_memory_id=cand.memory_id,
                    target_memory_id=primary.memory_id,
                    relation_type="consolidated_from",
                    reason=f"Consolidated duplicate/redundant memory (lexical={jaccard:.2f}, entities={ent_overlap:.2f}).",
                    confidence=round(min(0.95, 0.5 * jaccard + 0.5 * ent_overlap), 2),
                )
            )
            merged_pairs.append(
                {
                    "primary_memory_id": primary.memory_id,
                    "archived_memory_id": cand.memory_id,
                    "primary_content": primary.content,
                    "archived_content": cand.content,
                    "jaccard": round(jaccard, 2),
                    "cosine": round(cos, 2),
                    "entity_overlap": round(ent_overlap, 2),
                }
            )

    # Flag very old temporary memories as expired
    now = datetime.now(timezone.utc)
    temp_mems = db.query(Memory).filter(Memory.user_id == user_id, Memory.status == "temporary").all()
    for tm in temp_mems:
        created = tm.created_at if tm.created_at.tzinfo else tm.created_at.replace(tzinfo=timezone.utc)
        age_days = (now - created).days
        if age_days >= 14:
            tm.status = "expired"
            flagged_expired.append(tm.memory_id)
            db.add(
                MemoryHistory(
                    memory_id=tm.memory_id,
                    user_id=user_id,
                    change_type="status_changed",
                    previous_content=tm.content,
                    new_content=tm.content,
                    previous_status="temporary",
                    new_status="expired",
                    note=f"Temporary memory expired after {age_days} days during consolidation.",
                )
            )

    db.flush()
    return {
        "scanned": len(memories),
        "consolidated_count": len(merged_pairs),
        "merged_pairs": merged_pairs,
        "expired_temporary_count": len(flagged_expired),
        "expired_memory_ids": flagged_expired,
    }
