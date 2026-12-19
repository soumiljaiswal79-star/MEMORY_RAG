from collections import Counter, defaultdict

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.envelope import ok_response
from app.database.session import get_db
from app.models.analytics import RetrievalLog
from app.models.conversation import Conversation
from app.models.graph import GraphEdge, GraphNode
from app.models.memory import Contradiction, Memory, MemoryHistory
from app.models.user import User

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/overview")
def analytics_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    memories = db.query(Memory).filter(Memory.user_id == current_user.id).all()
    convs = db.query(Conversation).filter(Conversation.user_id == current_user.id).order_by(Conversation.updated_at.desc()).all()
    nodes = db.query(GraphNode).filter(GraphNode.user_id == current_user.id).all()
    edges = db.query(GraphEdge).filter(GraphEdge.user_id == current_user.id).all()
    contradictions = db.query(Contradiction).filter(Contradiction.user_id == current_user.id).all()
    logs = db.query(RetrievalLog).filter(RetrievalLog.user_id == current_user.id).order_by(RetrievalLog.created_at.desc()).all()

    active_count = sum(1 for m in memories if m.status in ("current", "temporary"))
    historical_count = sum(1 for m in memories if m.status in ("historical", "updated", "expired"))
    entity_set = {e for m in memories for e in (m.entities or [])}
    open_contradictions = sum(1 for c in contradictions if c.status == "open")

    # Category distribution
    cat_counter = Counter(m.category for m in memories)
    categories = [{"category": k, "count": v} for k, v in cat_counter.most_common()]

    # Activity timeline grouped by date
    daily_mem: dict[str, int] = defaultdict(int)
    daily_ret: dict[str, int] = defaultdict(int)
    for m in memories:
        daily_mem[m.created_at.strftime("%Y-%m-%d")] += 1
    for l in logs:
        daily_ret[l.created_at.strftime("%Y-%m-%d")] += 1
    all_dates = sorted(set(daily_mem.keys()) | set(daily_ret.keys()))
    timeline = [{"date": d, "memories": daily_mem[d], "retrievals": daily_ret[d]} for d in all_dates[-14:]]

    recent_memories = sorted(memories, key=lambda x: x.updated_at, reverse=True)[:5]
    frequent_memories = sorted(memories, key=lambda x: x.access_count, reverse=True)[:5]

    return ok_response(
        data={
            "counts": {
                "total_memories": len(memories),
                "active_memories": active_count,
                "historical_memories": historical_count,
                "total_conversations": len(convs),
                "entities_identified": len(entity_set),
                "graph_nodes": len(nodes),
                "graph_connections": len(edges),
                "contradictions_total": len(contradictions),
                "contradictions_open": open_contradictions,
                "retrieval_activity": len(logs),
            },
            "categories": categories,
            "timeline": timeline,
            "recent_memories": [
                {
                    "memory_id": m.memory_id,
                    "content": m.content,
                    "category": m.category,
                    "status": m.status,
                    "importance_score": m.importance_score,
                    "is_demo": m.is_demo,
                    "updated_at": m.updated_at.isoformat(),
                }
                for m in recent_memories
            ],
            "frequently_retrieved": [
                {
                    "memory_id": m.memory_id,
                    "content": m.content,
                    "category": m.category,
                    "access_count": m.access_count,
                    "importance_score": m.importance_score,
                }
                for m in frequent_memories
            ],
            "recent_conversations": [
                {
                    "id": c.id,
                    "title": c.title,
                    "message_count": c.message_count,
                    "is_demo": c.is_demo,
                    "updated_at": c.updated_at.isoformat(),
                }
                for c in convs[:5]
            ],
        }
    )


@router.get("/memories")
def analytics_memories(
    category: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Memory).filter(Memory.user_id == current_user.id)
    if category.strip():
        q = q.filter(Memory.category == category.strip())
    memories = q.all()
    history = db.query(MemoryHistory).filter(MemoryHistory.user_id == current_user.id).all()
    contradictions = db.query(Contradiction).filter(Contradiction.user_id == current_user.id).all()

    by_date: dict[str, int] = defaultdict(int)
    by_status = Counter(m.status for m in memories)
    by_category = Counter(m.category for m in memories)
    by_source = Counter(m.statement_source for m in memories)
    entity_access: dict[str, int] = defaultdict(int)

    for m in memories:
        by_date[m.created_at.strftime("%Y-%m-%d")] += 1
        for ent in m.entities or []:
            entity_access[ent] += max(1, m.access_count or 0)

    updates_by_date: dict[str, int] = defaultdict(int)
    for h in history:
        if h.change_type in ("updated", "superseded", "consolidated", "resolved"):
            updates_by_date[h.created_at.strftime("%Y-%m-%d")] += 1

    contra_stats = Counter(c.status for c in contradictions)

    return ok_response(
        data={
            "creation_over_time": [{"date": d, "count": by_date[d]} for d in sorted(by_date.keys())],
            "update_frequency": [{"date": d, "updates": updates_by_date[d]} for d in sorted(updates_by_date.keys())],
            "by_category": [{"category": k, "count": v} for k, v in by_category.most_common()],
            "by_status": [{"status": k, "count": v} for k, v in by_status.most_common()],
            "by_source": [{"source": k, "count": v} for k, v in by_source.most_common()],
            "contradiction_stats": [{"status": k, "count": v} for k, v in contra_stats.most_common()],
            "most_accessed_entities": [
                {"entity": k, "score": v} for k, v in sorted(entity_access.items(), key=lambda x: x[1], reverse=True)[:10]
            ],
        }
    )


@router.get("/retrieval")
def analytics_retrieval(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    logs = db.query(RetrievalLog).filter(RetrievalLog.user_id == current_user.id).order_by(RetrievalLog.created_at.asc()).all()
    if not logs:
        return ok_response(
            data={
                "total_queries": 0,
                "success_rate": 0.0,
                "avg_latency_ms": 0.0,
                "avg_results": 0.0,
                "source_breakdown": {"vector_hits": 0, "bm25_hits": 0, "graph_hits": 0},
                "over_time": [],
                "recent_logs": [],
            }
        )

    total = len(logs)
    succeeded = sum(1 for l in logs if l.succeeded)
    avg_latency = round(sum(l.latency_ms for l in logs) / total, 2)
    avg_results = round(sum(l.result_count for l in logs) / total, 2)

    by_date: dict[str, dict[str, float]] = defaultdict(lambda: {"count": 0, "latency_sum": 0.0, "hits": 0})
    for l in logs:
        d = l.created_at.strftime("%Y-%m-%d")
        by_date[d]["count"] += 1
        by_date[d]["latency_sum"] += l.latency_ms
        by_date[d]["hits"] += l.result_count

    over_time = [
        {
            "date": d,
            "queries": int(v["count"]),
            "avg_latency_ms": round(v["latency_sum"] / max(v["count"], 1), 2),
            "avg_results": round(v["hits"] / max(v["count"], 1), 2),
        }
        for d, v in sorted(by_date.items())
    ]

    return ok_response(
        data={
            "total_queries": total,
            "success_rate": round(succeeded / total, 4),
            "avg_latency_ms": avg_latency,
            "avg_results": avg_results,
            "source_breakdown": {
                "vector_hits": sum(l.vector_hit_count for l in logs),
                "bm25_hits": sum(l.bm25_hit_count for l in logs),
                "graph_hits": sum(l.graph_hit_count for l in logs),
            },
            "over_time": over_time,
            "recent_logs": [
                {
                    "id": l.id,
                    "query": l.query,
                    "result_count": l.result_count,
                    "latency_ms": l.latency_ms,
                    "succeeded": l.succeeded,
                    "graph_hit_count": l.graph_hit_count,
                    "provider_mode": l.provider_mode,
                    "created_at": l.created_at.isoformat(),
                }
                for l in reversed(logs[-15:])
            ],
        }
    )
