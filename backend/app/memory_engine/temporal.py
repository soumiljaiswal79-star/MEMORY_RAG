"""Temporal memory engine & contradiction detection.

Distinguishes:
- `update`: clear temporal evolution (e.g. "switched from Java to C++", "moved to X")
- `contradiction`: conflicting preference/fact on the same topic without explicit switch phrasing
- `unrelated`: distinct scope, project, or context (never falsely flags contradictions)
"""

import re
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy.orm import Session

from app.graph.sync import link_temporal_update_in_graph
from app.models.memory import Contradiction, Memory, MemoryHistory, MemoryRelation
from app.services.embedding_provider import cosine_similarity

ClassificationType = Literal["update", "contradiction", "unrelated"]

_UPDATE_CUES = [
    "switched to", "switched from", "moved to", "migrated to", "changed to",
    "no longer", "instead of", "now use", "now using", "upgraded to", "replaced",
    "formerly", "previously", "stopped using",
]

_OPPOSING_VALUES = [
    {"java", "c++", "python", "rust", "go", "javascript", "typescript"},
    {"postgresql", "postgres", "mongodb", "mysql", "sqlite"},
    {"docker compose", "kubernetes", "k8s"},
    {"dark", "light"},
    {"gemini", "openai"},
    {"react", "vue", "angular", "svelte"},
    {"fastapi", "flask", "django", "express"},
]

_STOP = {"the", "and", "for", "with", "that", "this", "from", "have", "user", "using", "use", "will", "now", "are", "was", "been", "into", "about", "more", "some"}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9\+\#]{2,}", text.lower()) if t not in _STOP}


def _find_opposing_terms(old_text: str, new_text: str) -> tuple[bool, list[str], list[str]]:
    old_low = old_text.lower()
    new_low = new_text.lower()
    for group in _OPPOSING_VALUES:
        old_hits = [g for g in group if re.search(rf"(?<![a-z0-9]){re.escape(g)}(?![a-z0-9])", old_low)]
        new_hits = [g for g in group if re.search(rf"(?<![a-z0-9]){re.escape(g)}(?![a-z0-9])", new_low)]
        if old_hits and new_hits and set(old_hits) != set(new_hits):
            return True, old_hits, new_hits
    return False, [], []


def classify_relationship(
    existing: Memory,
    new_content: str,
    new_topic_key: str,
    new_category: str,
    new_vector: list[float],
) -> tuple[ClassificationType, float, str]:
    """Classify relationship between an existing current memory and a newly extracted memory."""
    if existing.status not in ("current", "updated"):
        return "unrelated", 0.0, ""

    # Respect context separation: different projects are rarely contradictory
    if existing.category == "project" and new_category == "project":
        same_topic = bool(existing.topic_key and new_topic_key and existing.topic_key == new_topic_key)
        if not same_topic:
            return "unrelated", 0.0, ""

    old_toks = _tokens(existing.content)
    new_toks = _tokens(new_content)
    jaccard = len(old_toks & new_toks) / max(len(old_toks | new_toks), 1)
    cos = cosine_similarity(existing.embedding_json or [], new_vector)
    same_topic = bool(existing.topic_key and new_topic_key and existing.topic_key == new_topic_key)
    has_opposing, old_terms, new_terms = _find_opposing_terms(existing.content, new_content)
    new_low = new_content.lower()
    has_update_cue = any(cue in new_low for cue in _UPDATE_CUES)

    # Clear explicit temporal switch on same topic or with opposing tech/values
    if has_update_cue and (same_topic or has_opposing or cos >= 0.35 or jaccard >= 0.25):
        reason = (
            f"Temporal switch detected ({', '.join(old_terms)} → {', '.join(new_terms)})."
            if has_opposing
            else "Explicit change phrasing on the same topic."
        )
        conf = min(0.95, 0.72 + (0.15 if has_opposing else 0.0) + (0.08 if same_topic else 0.0))
        return "update", round(conf, 2), reason

    # Opposing preference/decision on same topic without explicit switch cue => contradiction for user review
    if has_opposing and (same_topic or cos >= 0.32 or jaccard >= 0.22):
        # Only flag if categories are compatible (preference/technical_decision/fact)
        if existing.category in ("preference", "technical_decision", "fact") and new_category in (
            "preference", "technical_decision", "fact"
        ):
            reason = (
                f"Conflicting values detected on topic '{existing.topic_key or new_topic_key}': "
                f"existing references {old_terms} while new statement references {new_terms}."
            )
            return "contradiction", round(min(0.92, 0.68 + 0.16 * cos), 2), reason

    # Direct negation on high-overlap memory
    neg_old = any(w in existing.content.lower() for w in [" prefer ", " like ", " love ", " always ", " use "])
    neg_new = any(w in new_low for w in ["dislike", "hate", "never ", "don't ", "do not ", "stopped "])
    if neg_old and neg_new and (same_topic or jaccard >= 0.30 or cos >= 0.45):
        return "contradiction", 0.74, "Polarity shift detected against an existing preference or decision."

    return "unrelated", 0.0, ""


def apply_temporal_and_contradiction_checks(
    db: Session,
    user_id: str,
    new_memory: Memory,
    new_vector: list[float],
    enable_temporal: bool = True,
    enable_contradiction: bool = True,
) -> dict[str, list[str]]:
    """Compare new memory against user's current memories and apply updates or open contradictions."""
    existing_memories = (
        db.query(Memory)
        .filter(
            Memory.user_id == user_id,
            Memory.memory_id != new_memory.memory_id,
            Memory.status == "current",
        )
        .all()
    )

    superseded_ids: list[str] = []
    contradiction_ids: list[str] = []

    for old in existing_memories:
        rel_type, conf, reason = classify_relationship(
            old, new_memory.content, new_memory.topic_key, new_memory.category, new_vector
        )
        if rel_type == "update" and enable_temporal:
            old_status = old.status
            old.status = "historical"
            old.superseded_by_id = new_memory.memory_id
            new_memory.supersedes_id = old.memory_id
            db.add(
                MemoryHistory(
                    memory_id=old.memory_id,
                    user_id=user_id,
                    change_type="superseded",
                    previous_content=old.content,
                    new_content=old.content,
                    previous_status=old_status,
                    new_status="historical",
                    note=f"Superseded by newer memory {new_memory.memory_id}: {reason}",
                )
            )
            db.add(
                MemoryRelation(
                    user_id=user_id,
                    source_memory_id=old.memory_id,
                    target_memory_id=new_memory.memory_id,
                    relation_type="update",
                    reason=reason,
                    confidence=conf,
                )
            )
            link_temporal_update_in_graph(db, old, new_memory)
            superseded_ids.append(old.memory_id)

        elif rel_type == "contradiction" and enable_contradiction:
            # Avoid duplicate open contradiction records
            dup = (
                db.query(Contradiction)
                .filter(
                    Contradiction.user_id == user_id,
                    Contradiction.existing_memory_id == old.memory_id,
                    Contradiction.new_memory_id == new_memory.memory_id,
                )
                .first()
            )
            if not dup:
                c = Contradiction(
                    user_id=user_id,
                    existing_memory_id=old.memory_id,
                    new_memory_id=new_memory.memory_id,
                    classification="contradiction",
                    reason=reason,
                    confidence=conf,
                    status="open",
                )
                db.add(c)
                db.flush()
                db.add(
                    MemoryRelation(
                        user_id=user_id,
                        source_memory_id=old.memory_id,
                        target_memory_id=new_memory.memory_id,
                        relation_type="contradiction",
                        reason=reason,
                        confidence=conf,
                    )
                )
                contradiction_ids.append(c.id)

    db.flush()
    return {"superseded_ids": superseded_ids, "contradiction_ids": contradiction_ids}


def resolve_contradiction(
    db: Session,
    user_id: str,
    contradiction_id: str,
    action: str,
    note: str = "",
    manual_content: str | None = None,
) -> Contradiction | None:
    c = (
        db.query(Contradiction)
        .filter(Contradiction.id == contradiction_id, Contradiction.user_id == user_id)
        .first()
    )
    if not c:
        return None

    old_m = db.query(Memory).filter(Memory.memory_id == c.existing_memory_id, Memory.user_id == user_id).first()
    new_m = db.query(Memory).filter(Memory.memory_id == c.new_memory_id, Memory.user_id == user_id).first()

    if action == "accept_new":
        if old_m and new_m:
            prev_status = old_m.status
            old_m.status = "historical"
            old_m.superseded_by_id = new_m.memory_id
            new_m.status = "current"
            new_m.supersedes_id = old_m.memory_id
            db.add(
                MemoryHistory(
                    memory_id=old_m.memory_id,
                    user_id=user_id,
                    change_type="resolved",
                    previous_content=old_m.content,
                    new_content=old_m.content,
                    previous_status=prev_status,
                    new_status="historical",
                    note=note or f"Accepted newer memory {new_m.memory_id}.",
                )
            )
            link_temporal_update_in_graph(db, old_m, new_m)
        c.status = "resolved_accept_new"

    elif action == "retain_both":
        if old_m:
            old_m.status = "current"
        if new_m:
            new_m.status = "current"
        c.status = "resolved_retain_both"

    elif action == "mark_outdated":
        if old_m:
            prev = old_m.status
            old_m.status = "expired"
            db.add(
                MemoryHistory(
                    memory_id=old_m.memory_id,
                    user_id=user_id,
                    change_type="status_changed",
                    previous_content=old_m.content,
                    new_content=old_m.content,
                    previous_status=prev,
                    new_status="expired",
                    note=note or "Marked outdated during contradiction resolution.",
                )
            )
        c.status = "resolved_mark_outdated"

    elif action == "manual":
        if new_m and manual_content and manual_content.strip():
            prev_content = new_m.content
            new_m.content = manual_content.strip()
            new_m.status = "current"
            db.add(
                MemoryHistory(
                    memory_id=new_m.memory_id,
                    user_id=user_id,
                    change_type="resolved",
                    previous_content=prev_content,
                    new_content=new_m.content,
                    previous_status=new_m.status,
                    new_status="current",
                    note=note or "Manually resolved contradiction.",
                )
            )
        if old_m:
            old_m.status = "historical"
        c.status = "resolved_manual"

    c.resolution_note = note
    c.resolved_at = datetime.now(timezone.utc)
    db.flush()
    return c
