"""Multi-factor importance scoring for long-term memory durability."""

from app.schemas import ExtractedMemoryCandidate


_CATEGORY_BASE = {
    "project": 0.78,
    "technical_decision": 0.76,
    "goal": 0.72,
    "preference": 0.68,
    "relationship": 0.68,
    "learning_interest": 0.64,
    "event": 0.58,
    "fact": 0.56,
}


def compute_importance_score(
    candidate: ExtractedMemoryCandidate,
    existing_mention_count: int = 0,
) -> float:
    """Compute importance in [0, 1] from:
    - category / long-term relevance
    - repeated mentions across conversations
    - explicit user instructions ("remember that...")
    - project significance (entities & technical stack)
    - future usefulness vs temporary status
    """
    base = _CATEGORY_BASE.get(candidate.category, 0.55)
    llm_signal = float(candidate.importance_score)
    score = 0.55 * base + 0.45 * llm_signal

    # Explicit user request to remember
    if candidate.is_explicit_remember:
        score += 0.18

    # Project/entity richness signals durable future usefulness
    entity_bonus = min(0.10, len(candidate.entities) * 0.025)
    score += entity_bonus

    # Repeated mention reinforcement
    if existing_mention_count > 0:
        score += min(0.12, existing_mention_count * 0.04)

    # Demote temporary remarks
    if candidate.is_temporary or candidate.status == "temporary":
        score -= 0.25

    # Inferred facts are slightly lower than direct user statements
    if candidate.statement_source == "ai_inferred":
        score -= 0.08

    return round(max(0.05, min(0.99, score)), 3)
