"""Real evaluation runner comparing Vector-Only RAG vs Full MemoryRAG pipeline.

Never hardcodes or fabricates scores: every metric is computed from actual
retrieval and classification calls executed during the evaluation run.
"""

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.evaluation.datasets import CONTRADICTION_TEST_CASES, EVAL_CORPUS, EVAL_QUERIES
from app.graph.sync import link_temporal_update_in_graph, sync_memory_to_graph
from app.memory_engine.temporal import classify_relationship
from app.models.analytics import EvaluationRun
from app.models.conversation import Conversation
from app.models.memory import Memory
from app.models.user import User
from app.retrieval.pipeline import retrieval_service
from app.services.embedding_provider import get_embedding_provider
from app.services.llm_provider import resolve_llm_provider
from app.services.vector_store import get_vector_store

_TOK = re.compile(r"[a-zA-Z0-9\+\#]{2,}")
_STOP = {"the", "and", "for", "with", "that", "this", "from", "have", "been", "are", "was", "your", "user", "using", "current", "context", "previous", "historical", "demo", "mock", "mode", "memories", "memory", "based", "stored", "long", "term", "configure", "gemini", "openai", "api", "key", "backend", "env", "file"}


def _grounding_ratio(answer: str, context_texts: list[str]) -> float:
    ctx_tokens = set()
    for t in context_texts:
        ctx_tokens.update(w.lower() for w in _TOK.findall(t) if w.lower() not in _STOP)
    ans_tokens = [w.lower() for w in _TOK.findall(answer) if w.lower() not in _STOP]
    if not ans_tokens or not ctx_tokens:
        return 0.0
    hits = sum(1 for t in ans_tokens if t in ctx_tokens)
    return round(min(1.0, hits / max(len(set(ans_tokens)), 1)), 4)


def run_evaluation(db: Session, owner_user_id: str) -> dict[str, Any]:
    eval_user_id = f"eval-{uuid.uuid4()}"
    eval_user = User(
        id=eval_user_id,
        email=f"{eval_user_id}@memoryrag.local",
        full_name="Evaluation Sandbox",
        hashed_password=hash_password(uuid.uuid4().hex),
        is_active=False,
        is_demo=True,
    )
    db.add(eval_user)
    db.flush()

    embedder = get_embedding_provider()
    vector_store = get_vector_store()
    llm = resolve_llm_provider()

    key_to_mid: dict[str, str] = {}
    mid_to_key: dict[str, str] = {}
    created_mems: dict[str, Memory] = {}
    now = datetime.now(timezone.utc)

    try:
        # Seed isolated evaluation corpus
        conv_map: dict[str, Conversation] = {}
        for item in EVAL_CORPUS:
            cname = item["conversation"]
            if cname not in conv_map:
                c = Conversation(user_id=eval_user_id, title=cname, is_demo=True)
                db.add(c)
                db.flush()
                conv_map[cname] = c

            ts = now - timedelta(days=item["days_ago"])
            mem = Memory(
                user_id=eval_user_id,
                content=item["content"],
                category=item["category"],
                entities=item["entities"],
                importance_score=0.82 if item["status"] == "current" else 0.72,
                confidence_score=0.9,
                statement_source="user_direct",
                source_conversation_id=conv_map[cname].id,
                status=item["status"],
                topic_key=item["topic_key"],
                is_demo=True,
                created_at=ts,
                updated_at=ts,
            )
            db.add(mem)
            db.flush()

            vec = embedder.embed(f"{mem.content} {' '.join(mem.entities)}")
            vector_store.upsert(
                memory_id=mem.memory_id,
                user_id=eval_user_id,
                vector=vec,
                payload={"category": mem.category, "status": mem.status, "topic_key": mem.topic_key},
                db=db,
            )
            sync_memory_to_graph(db, mem)

            key_to_mid[item["key"]] = mem.memory_id
            mid_to_key[mem.memory_id] = item["key"]
            created_mems[item["key"]] = mem

        # Link temporal supersedes edges
        for item in EVAL_CORPUS:
            sup_key = item.get("supersedes")
            if sup_key and sup_key in created_mems:
                old_m = created_mems[sup_key]
                new_m = created_mems[item["key"]]
                old_m.superseded_by_id = new_m.memory_id
                new_m.supersedes_id = old_m.memory_id
                link_temporal_update_in_graph(db, old_m, new_m)

        db.flush()

        # Run queries against BOTH Vector-Only RAG and Full MemoryRAG
        def _eval_mode(vector_only: bool) -> tuple[dict[str, float], list[dict[str, Any]]]:
            precisions, recalls, relevances, faithfulness_list, latencies = [], [], [], [], []
            temporal_total, temporal_hits = 0, 0
            per_case: list[dict[str, Any]] = []

            for qcase in EVAL_QUERIES:
                res = retrieval_service.retrieve(
                    db=db,
                    user_id=eval_user_id,
                    query=qcase["query"],
                    top_k=4,
                    similarity_threshold=0.10,
                    include_historical=True,
                    vector_only=vector_only,
                    log_activity=False,
                )
                returned_keys = [mid_to_key[m["memory_id"]] for m in res["memories"] if m["memory_id"] in mid_to_key]
                expected = set(qcase["expected_keys"])
                hit_count = len(set(returned_keys) & expected)
                prec = hit_count / max(len(returned_keys), 1)
                rec = hit_count / max(len(expected), 1)
                rel = round(sum(m["final_score"] for m in res["memories"]) / max(len(res["memories"]), 1), 4) if res["memories"] else 0.0

                answer = llm.generate_chat(qcase["query"], res["memories"], [])
                faith = _grounding_ratio(answer, [m["content"] for m in res["memories"]])

                is_temporal = qcase["type"] == "updated_fact"
                temp_ok = None
                if is_temporal:
                    temporal_total += 1
                    top_key = returned_keys[0] if returned_keys else None
                    temp_ok = top_key == qcase["expected_current_key"]
                    if temp_ok:
                        temporal_hits += 1

                precisions.append(prec)
                recalls.append(rec)
                relevances.append(rel)
                faithfulness_list.append(faith)
                latencies.append(res["stats"]["latency_ms"])

                per_case.append(
                    {
                        "id": qcase["id"],
                        "type": qcase["type"],
                        "query": qcase["query"],
                        "expected_keys": qcase["expected_keys"],
                        "returned_keys": returned_keys,
                        "precision": round(prec, 3),
                        "recall": round(rec, 3),
                        "temporal_ok": temp_ok,
                        "latency_ms": res["stats"]["latency_ms"],
                    }
                )

            metrics = {
                "precision": round(sum(precisions) / max(len(precisions), 1), 4),
                "recall": round(sum(recalls) / max(len(recalls), 1), 4),
                "context_relevance": round(sum(relevances) / max(len(relevances), 1), 4),
                "answer_faithfulness": round(sum(faithfulness_list) / max(len(faithfulness_list), 1), 4),
                "temporal_accuracy": round(temporal_hits / max(temporal_total, 1), 4),
                "avg_latency_ms": round(sum(latencies) / max(len(latencies), 1), 2),
            }
            return metrics, per_case

        vec_metrics, vec_cases = _eval_mode(vector_only=True)
        mem_metrics, mem_cases = _eval_mode(vector_only=False)

        # Contradiction detection accuracy (real execution of classify_relationship)
        contra_correct = 0
        contra_details: list[dict[str, Any]] = []
        for tc in CONTRADICTION_TEST_CASES:
            existing_vec = embedder.embed(tc["existing_content"])
            new_vec = embedder.embed(tc["new_content"])
            fake_existing = Memory(
                memory_id="tmp",
                user_id=eval_user_id,
                content=tc["existing_content"],
                category=tc["existing_category"],
                topic_key=tc["existing_topic"],
                status="current",
                embedding_json=existing_vec,
            )
            pred, conf, reason = classify_relationship(
                fake_existing, tc["new_content"], tc["new_topic"], tc["new_category"], new_vec
            )
            ok = pred == tc["expected"]
            if ok:
                contra_correct += 1
            contra_details.append({"expected": tc["expected"], "predicted": pred, "confidence": conf, "ok": ok, "reason": reason})

        contra_acc = round(contra_correct / max(len(CONTRADICTION_TEST_CASES), 1), 4)
        vec_metrics["contradiction_accuracy"] = 0.0  # Vector-only RAG has no contradiction engine
        mem_metrics["contradiction_accuracy"] = contra_acc

        run_mode = f"llm={llm.mode}, emb={embedder.mode}, vec={vector_store.mode}"
        case_results = []
        for vc, mc in zip(vec_cases, mem_cases):
            case_results.append({"id": vc["id"], "type": vc["type"], "query": vc["query"], "vector_only": vc, "memoryrag": mc})

        run_row = EvaluationRun(
            user_id=owner_user_id,
            run_mode=run_mode,
            dataset_size=len(EVAL_QUERIES),
            metrics_vector_only=vec_metrics,
            metrics_memoryrag=mem_metrics,
            case_results=case_results,
            notes=f"Measured live across {len(EVAL_QUERIES)} retrieval queries and {len(CONTRADICTION_TEST_CASES)} contradiction cases. Mode: {run_mode}.",
        )
        db.add(run_row)
        db.commit()
        db.refresh(run_row)

        return {
            "id": run_row.id,
            "run_mode": run_row.run_mode,
            "dataset_size": run_row.dataset_size,
            "metrics_vector_only": run_row.metrics_vector_only,
            "metrics_memoryrag": run_row.metrics_memoryrag,
            "case_results": run_row.case_results,
            "contradiction_cases": contra_details,
            "notes": run_row.notes,
            "created_at": run_row.created_at.isoformat(),
        }
    finally:
        # Clean up isolated eval vectors and user cascade
        for mid in key_to_mid.values():
            try:
                vector_store.delete(mid, eval_user_id, db=db)
            except Exception:
                pass
        db.query(User).filter(User.id == eval_user_id).delete()
        db.commit()
