"""Separate Semantic Retrieval Service.

Pipeline stages:
1. Query analysis & entity/temporal intent detection
2. Query expansion
3. Query embedding
4. Vector similarity search (Qdrant / labelled SQL cosine mock)
5. BM25 Okapi keyword search
6. Hybrid RRF fusion (LlamaIndex bridge)
7. Cross-encoder reranking
8. Threshold & top-k filtering
9. Knowledge graph multi-hop expansion (context reconstruction)
10. Attribution assembly (originating conversation, timestamp, scores, source)
11. Access count update + RetrievalLog persistence
"""

import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.graph.store import get_graph_store
from app.models.analytics import RetrievalLog
from app.models.conversation import Conversation
from app.models.memory import Memory
from app.models.settings import UserSettings
from app.retrieval.bm25 import BM25Index
from app.retrieval.llamaindex_bridge import get_orchestrator
from app.retrieval.query_analyzer import analyze_query
from app.services.embedding_provider import get_embedding_provider
from app.services.reranker import get_reranker
from app.services.vector_store import get_vector_store


class RetrievalService:
    def retrieve(
        self,
        db: Session,
        user_id: str,
        query: str,
        conversation_id: str | None = None,
        top_k: int | None = None,
        similarity_threshold: float | None = None,
        graph_hops: int | None = None,
        include_historical: bool = True,
        categories: list[str] | None = None,
        vector_only: bool = False,
        log_activity: bool = True,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        settings = get_settings()
        user_cfg = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()

        eff_top_k = top_k if top_k is not None else (user_cfg.top_k if user_cfg else settings.default_top_k)
        eff_thresh = (
            similarity_threshold
            if similarity_threshold is not None
            else (user_cfg.similarity_threshold if user_cfg else settings.default_similarity_threshold)
        )
        eff_hops = (
            graph_hops
            if graph_hops is not None
            else (0 if vector_only else (user_cfg.graph_hops if user_cfg else settings.default_graph_hops))
        )

        # Fetch strictly user-scoped memories
        mem_q = db.query(Memory).filter(Memory.user_id == user_id)
        if not include_historical:
            mem_q = mem_q.filter(Memory.status.in_(["current", "temporary"]))
        if categories:
            mem_q = mem_q.filter(Memory.category.in_(categories))
        user_memories = mem_q.all()
        mem_map = {m.memory_id: m for m in user_memories}

        analysis = analyze_query(query)
        embedder = get_embedding_provider()
        vector_store = get_vector_store()
        reranker = get_reranker()
        orchestrator = get_orchestrator()
        graph_store = get_graph_store()

        # Vector search across original + expanded queries (only original when vector_only=True)
        queries_to_run = [query] if vector_only else analysis.expanded_queries
        vector_best: dict[str, float] = {}
        for q_text in queries_to_run:
            q_vec = embedder.embed(q_text)
            hits = vector_store.search(
                user_id=user_id,
                query_vector=q_vec,
                top_k=max(eff_top_k * 3, 20),
                include_historical=include_historical,
                categories=categories,
                db=db,
            )
            for mid, score in hits:
                if mid in mem_map:
                    vector_best[mid] = max(vector_best.get(mid, 0.0), score)
        vector_hits = sorted(vector_best.items(), key=lambda x: x[1], reverse=True)

        if vector_only:
            filtered = [(mid, s) for mid, s in vector_hits if s >= eff_thresh][:eff_top_k]
            items = self._hydrate_results(
                db,
                user_id,
                [
                    {
                        "memory_id": mid,
                        "vector_score": s,
                        "bm25_score": 0.0,
                        "rerank_score": s,
                        "final_score": s,
                        "sources": ["vector"],
                    }
                    for mid, s in filtered
                ],
                mem_map,
            )
            latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            return {
                "query": query,
                "analysis": analysis.__dict__,
                "memories": items,
                "stats": {
                    "vector_hits": len(vector_hits),
                    "bm25_hits": 0,
                    "graph_hits": 0,
                    "returned": len(items),
                    "latency_ms": latency_ms,
                    "mode": "vector_only",
                    "vector_provider": vector_store.provider_name,
                    "embedding_provider": embedder.provider_name,
                    "reranker_provider": "none",
                    "graph_provider": "none",
                },
            }

        # BM25 keyword search across original + expanded queries
        bm25_docs = [(m.memory_id, f"{m.content} {' '.join(m.entities or [])} {m.category}") for m in user_memories]
        bm25_idx = BM25Index(bm25_docs)
        bm25_best: dict[str, float] = {}
        for q_text in queries_to_run:
            for mid, score in bm25_idx.search(q_text, top_k=max(eff_top_k * 3, 20)):
                bm25_best[mid] = max(bm25_best.get(mid, 0.0), score)
        bm25_hits = sorted(bm25_best.items(), key=lambda x: x[1], reverse=True)

        # Hybrid RRF fusion
        fused = orchestrator.fuse_reciprocal_rank(vector_hits, bm25_hits)
        candidates = fused[: max(eff_top_k * 2, 16)]

        # Cross-encoder reranking
        doc_texts = [f"{mem_map[c['memory_id']].content} ({', '.join(mem_map[c['memory_id']].entities or [])})" for c in candidates]
        rr_scores = reranker.score_pairs(query, doc_texts) if candidates else []
        expanded_rr = reranker.score_pairs(" ".join(analysis.expanded_queries), doc_texts) if candidates else []

        for idx, c in enumerate(candidates):
            mem = mem_map[c["memory_id"]]
            ce_score = max(rr_scores[idx], expanded_rr[idx] * 0.85)
            c["rerank_score"] = round(ce_score, 4)
            # Combine hybrid semantic, reranker, importance, and temporal recency
            status_boost = 0.08 if mem.status == "current" else (0.04 if analysis.temporal_intent else -0.05)
            c["final_score"] = round(
                min(
                    1.0,
                    max(
                        0.0,
                        0.38 * c["vector_score"]
                        + 0.24 * c["bm25_score"]
                        + 0.30 * ce_score
                        + 0.08 * float(mem.importance_score)
                        + status_boost,
                    ),
                ),
                4,
            )

        candidates.sort(key=lambda x: x["final_score"], reverse=True)
        selected = [c for c in candidates if c["final_score"] >= eff_thresh][:eff_top_k]

        # Ensure temporal companions are included when user asks about changes/history or project continuation
        selected_ids = {c["memory_id"] for c in selected}
        if analysis.temporal_intent or include_historical:
            companion_entries: list[dict[str, Any]] = []
            for c in list(selected):
                mem = mem_map[c["memory_id"]]
                for link_id in (mem.supersedes_id, mem.superseded_by_id):
                    if link_id and link_id in mem_map and link_id not in selected_ids:
                        if analysis.temporal_intent or mem_map[link_id].status == "current":
                            companion_entries.append(
                                {
                                    "memory_id": link_id,
                                    "vector_score": 0.0,
                                    "bm25_score": 0.0,
                                    "rerank_score": round(c["rerank_score"] * 0.75, 4),
                                    "final_score": round(c["final_score"] * 0.78, 4),
                                    "sources": ["temporal_link"],
                                }
                            )
                            selected_ids.add(link_id)
            selected.extend(companion_entries[:3])

        # Graph hop expansion for context reconstruction
        graph_hit_count = 0
        if eff_hops > 0 and selected:
            seed_ids = [c["memory_id"] for c in selected[:4]]
            connected_ids = graph_store.get_connected_memory_ids(db, user_id, seed_ids, hops=eff_hops)
            for cid in connected_ids:
                if cid in mem_map and cid not in selected_ids and len(selected) < eff_top_k + 2:
                    cm = mem_map[cid]
                    if not include_historical and cm.status not in ("current", "temporary"):
                        continue
                    selected.append(
                        {
                            "memory_id": cid,
                            "vector_score": round(vector_best.get(cid, 0.0), 4),
                            "bm25_score": round(bm25_best.get(cid, 0.0), 4),
                            "rerank_score": 0.0,
                            "final_score": round(max(eff_thresh, 0.25 + 0.15 * float(cm.importance_score)), 4),
                            "sources": ["graph"],
                        }
                    )
                    selected_ids.add(cid)
                    graph_hit_count += 1

        selected.sort(key=lambda x: x["final_score"], reverse=True)
        items = self._hydrate_results(db, user_id, selected, mem_map)

        # Update access stats for retrieved memories
        if log_activity and items:
            now = datetime.now(timezone.utc)
            for item in items:
                m = mem_map.get(item["memory_id"])
                if m:
                    m.access_count = (m.access_count or 0) + 1
                    m.last_accessed_at = now

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        provider_mode = (
            "real"
            if (vector_store.mode == "real" and embedder.mode == "real" and reranker.mode == "real")
            else "hybrid-mock"
        )

        if log_activity:
            db.add(
                RetrievalLog(
                    user_id=user_id,
                    conversation_id=conversation_id,
                    query=query,
                    expanded_queries=analysis.expanded_queries,
                    entities_detected=analysis.entities,
                    retrieved_memory_ids=[i["memory_id"] for i in items],
                    result_count=len(items),
                    vector_hit_count=len(vector_hits),
                    bm25_hit_count=len(bm25_hits),
                    graph_hit_count=graph_hit_count,
                    latency_ms=latency_ms,
                    succeeded=len(items) > 0,
                    provider_mode=provider_mode,
                )
            )
            db.flush()

        return {
            "query": query,
            "analysis": analysis.__dict__,
            "memories": items,
            "stats": {
                "vector_hits": len(vector_hits),
                "bm25_hits": len(bm25_hits),
                "graph_hits": graph_hit_count,
                "returned": len(items),
                "latency_ms": latency_ms,
                "mode": provider_mode,
                "vector_provider": vector_store.provider_name,
                "embedding_provider": embedder.provider_name,
                "reranker_provider": reranker.provider_name,
                "graph_provider": graph_store.provider_name,
                "orchestrator_provider": orchestrator.provider_name,
            },
        }

    def _hydrate_results(
        self,
        db: Session,
        user_id: str,
        entries: list[dict[str, Any]],
        mem_map: dict[str, Memory],
    ) -> list[dict[str, Any]]:
        conv_ids = {mem_map[e["memory_id"]].source_conversation_id for e in entries if e["memory_id"] in mem_map and mem_map[e["memory_id"]].source_conversation_id}
        conv_titles: dict[str, str] = {}
        if conv_ids:
            convs = db.query(Conversation).filter(Conversation.user_id == user_id, Conversation.id.in_(conv_ids)).all()
            conv_titles = {c.id: c.title for c in convs}

        results: list[dict[str, Any]] = []
        for e in entries:
            m = mem_map.get(e["memory_id"])
            if not m:
                continue
            results.append(
                {
                    "memory_id": m.memory_id,
                    "content": m.content,
                    "category": m.category,
                    "entities": m.entities or [],
                    "importance_score": m.importance_score,
                    "confidence_score": m.confidence_score,
                    "statement_source": m.statement_source,
                    "status": m.status,
                    "topic_key": m.topic_key,
                    "source_conversation_id": m.source_conversation_id,
                    "source_conversation_title": conv_titles.get(m.source_conversation_id or "", "Manual / Earlier Memory"),
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                    "updated_at": m.updated_at.isoformat() if m.updated_at else None,
                    "supersedes_id": m.supersedes_id,
                    "superseded_by_id": m.superseded_by_id,
                    "vector_score": e["vector_score"],
                    "bm25_score": e["bm25_score"],
                    "rerank_score": e["rerank_score"],
                    "final_score": e["final_score"],
                    "sources": e["sources"],
                    "is_demo": m.is_demo,
                }
            )
        return results


retrieval_service = RetrievalService()
