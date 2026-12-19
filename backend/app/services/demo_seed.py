"""Realistic, clearly-labelled Demo Data Seeder.

Creates the demo user (demo@memoryrag.local / MemoryRAG2026!) and populates
cross-conversation memories illustrating:
- Day 1 -> Day 30 CCTV analytics project (YOLOv8, OpenCV, FastAPI)
- January -> March competitive programming switch (Java -> C++)
- Open contradiction awaiting user resolution (Docker Compose vs Kubernetes)
- Knowledge graph nodes & edges + realistic historical RetrievalLogs
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.graph.sync import link_temporal_update_in_graph, sync_memory_to_graph
from app.models.analytics import RetrievalLog
from app.models.conversation import Conversation, Message
from app.models.memory import Contradiction, Memory, MemoryHistory, MemoryRelation
from app.models.settings import UserSettings
from app.models.user import User
from app.services.embedding_provider import get_embedding_provider
from app.services.vector_store import get_vector_store


def seed_demo_data_for_user(db: Session, user: User) -> dict[str, int]:
    """Idempotently populate demo conversations, memories, graph, contradiction, and logs."""
    existing_demo = db.query(Conversation).filter(Conversation.user_id == user.id, Conversation.is_demo == True).first()  # noqa: E712
    if existing_demo:
        return {"conversations": 0, "memories": 0, "contradictions": 0}

    now = datetime.now(timezone.utc)
    embedder = get_embedding_provider()
    vector_store = get_vector_store()

    def _add_conv(title: str, days_ago: int, msgs: list[tuple[str, str]]) -> Conversation:
        created = now - timedelta(days=days_ago)
        c = Conversation(
            user_id=user.id,
            title=title,
            summary=msgs[0][1][:140] if msgs else "",
            is_demo=True,
            message_count=len(msgs),
            created_at=created,
            updated_at=created + timedelta(minutes=8),
        )
        db.add(c)
        db.flush()
        for idx, (role, content) in enumerate(msgs):
            db.add(
                Message(
                    conversation_id=c.id,
                    user_id=user.id,
                    role=role,
                    content=content,
                    provider_mode="demo-seed",
                    created_at=created + timedelta(minutes=idx * 2),
                )
            )
        db.flush()
        return c

    c_jan = _add_conv(
        "[Demo] Competitive Programming Setup (Jan)",
        90,
        [
            ("user", "I use Java for competitive programming and weekly Codeforces contests because I know the collections library well."),
            ("assistant", "Got it — I've recorded **Java** as your competitive programming language preference."),
        ],
    )
    c_day1 = _add_conv(
        "[Demo] Day 1 — CCTV Analytics Kickoff",
        30,
        [
            ("user", "I am building a real-time CCTV analytics project using YOLOv8 and OpenCV to detect people and vehicles across RTSP camera streams."),
            ("assistant", "Saved your CCTV analytics project stack (`YOLOv8`, `OpenCV`, `RTSP`). Ready whenever you want to design ingestion, tracking, or alerting."),
            ("user", "We decided to serve the analytics API with FastAPI and buffer frame events in Redis."),
            ("assistant", "Recorded those technical decisions (`FastAPI`, `Redis`) linked to your CCTV analytics project."),
        ],
    )
    c_infra = _add_conv(
        "[Demo] Deployment & Database Choices",
        20,
        [
            ("user", "I prefer PostgreSQL as my primary relational database and Docker Compose for small single-node deployments."),
            ("assistant", "Noted — PostgreSQL for primary relational storage and Docker Compose for lightweight deployments."),
        ],
    )
    c_mar = _add_conv(
        "[Demo] Switching CP Language (Mar)",
        12,
        [
            ("user", "I've switched to C++ for competitive programming because of faster execution and STL ergonomics."),
            ("assistant", "Updated your competitive programming preference: **C++** is now current, and **Java** has been preserved as historical context."),
        ],
    )
    c_k8s = _add_conv(
        "[Demo] Scaling Architecture Discussion",
        5,
        [
            ("user", "I prefer Kubernetes for deploying all backend services in production."),
            ("assistant", "I noticed this conflicts with your earlier preference for **Docker Compose**. I flagged it as a contradiction for your review."),
        ],
    )
    c_day30 = _add_conv(
        "[Demo] Day 30 — Continuing CCTV Project",
        1,
        [
            ("user", "Let's continue my CCTV project. What should we optimize next for multi-camera throughput?"),
            ("assistant", "Picking up your **CCTV analytics project** (`YOLOv8`, `OpenCV`, `RTSP`, `FastAPI`, `Redis`): the highest-leverage next step is batching frames per worker and exporting YOLOv8 to ONNX/TensorRT for lower GPU latency."),
        ],
    )

    mem_specs = [
        {
            "key": "cp_java",
            "conv": c_jan,
            "content": "Uses Java for competitive programming and weekly contests.",
            "category": "preference",
            "entities": ["Java", "competitive programming"],
            "importance": 0.72,
            "confidence": 0.90,
            "status": "historical",
            "topic_key": "competitive_programming_language",
            "days_ago": 90,
            "access_count": 3,
        },
        {
            "key": "cctv_main",
            "conv": c_day1,
            "content": "Building a real-time CCTV analytics project using YOLOv8 and OpenCV over RTSP streams.",
            "category": "project",
            "entities": ["CCTV", "YOLOv8", "OpenCV", "RTSP"],
            "importance": 0.94,
            "confidence": 0.95,
            "status": "current",
            "topic_key": "project_cctv_analytics",
            "days_ago": 30,
            "access_count": 11,
        },
        {
            "key": "cctv_api",
            "conv": c_day1,
            "content": "CCTV analytics project backend uses FastAPI and Redis for frame event buffering.",
            "category": "technical_decision",
            "entities": ["CCTV", "FastAPI", "Redis"],
            "importance": 0.86,
            "confidence": 0.91,
            "status": "current",
            "topic_key": "project_cctv_backend",
            "days_ago": 30,
            "access_count": 7,
        },
        {
            "key": "db_pg",
            "conv": c_infra,
            "content": "Prefers PostgreSQL as the primary relational database for production systems.",
            "category": "preference",
            "entities": ["PostgreSQL"],
            "importance": 0.80,
            "confidence": 0.89,
            "status": "current",
            "topic_key": "database_choice",
            "days_ago": 20,
            "access_count": 5,
        },
        {
            "key": "deploy_docker",
            "conv": c_infra,
            "content": "Prefers Docker Compose for single-node backend deployments.",
            "category": "technical_decision",
            "entities": ["Docker Compose"],
            "importance": 0.78,
            "confidence": 0.87,
            "status": "current",
            "topic_key": "deployment_strategy",
            "days_ago": 20,
            "access_count": 4,
        },
        {
            "key": "cp_cpp",
            "conv": c_mar,
            "content": "Switched to C++ for competitive programming for faster execution and STL ergonomics.",
            "category": "technical_decision",
            "entities": ["C++", "competitive programming"],
            "importance": 0.88,
            "confidence": 0.94,
            "status": "current",
            "topic_key": "competitive_programming_language",
            "days_ago": 12,
            "access_count": 6,
        },
        {
            "key": "learning_rag",
            "conv": c_mar,
            "content": "Exploring hybrid RAG architectures combining BM25, Qdrant vectors, and Neo4j knowledge graphs.",
            "category": "learning_interest",
            "entities": ["Qdrant", "Neo4j", "LlamaIndex"],
            "importance": 0.76,
            "confidence": 0.83,
            "status": "current",
            "topic_key": "learning_hybrid_rag",
            "days_ago": 9,
            "access_count": 4,
        },
        {
            "key": "org_team",
            "conv": c_infra,
            "content": "Works with the Applied Vision Engineering team at Vertex Labs.",
            "category": "relationship",
            "entities": ["Vertex Labs"],
            "importance": 0.71,
            "confidence": 0.85,
            "status": "current",
            "topic_key": "work_organization",
            "days_ago": 19,
            "access_count": 2,
        },
        {
            "key": "goal_benchmark",
            "conv": c_day30,
            "content": "Goal: reduce multi-camera YOLOv8 inference latency below 35ms per frame before the Q2 demo.",
            "category": "goal",
            "entities": ["CCTV", "YOLOv8"],
            "importance": 0.89,
            "confidence": 0.88,
            "status": "current",
            "topic_key": "goal_cctv_latency",
            "days_ago": 1,
            "access_count": 3,
        },
        {
            "key": "deploy_k8s",
            "conv": c_k8s,
            "content": "Prefers Kubernetes for deploying backend services in production.",
            "category": "preference",
            "entities": ["Kubernetes"],
            "importance": 0.81,
            "confidence": 0.84,
            "status": "current",
            "topic_key": "deployment_strategy",
            "days_ago": 5,
            "access_count": 2,
        },
        {
            "key": "event_demo",
            "conv": c_day30,
            "content": "Upcoming technical architecture review for the CCTV analytics pipeline next Friday.",
            "category": "event",
            "entities": ["CCTV"],
            "importance": 0.69,
            "confidence": 0.82,
            "status": "temporary",
            "topic_key": "event_cctv_review",
            "days_ago": 1,
            "access_count": 1,
        },
        {
            "key": "inferred_perf",
            "conv": c_mar,
            "content": "Tends to prioritize runtime performance and low-latency tooling across projects.",
            "category": "fact",
            "entities": ["C++", "YOLOv8", "Redis"],
            "importance": 0.66,
            "confidence": 0.72,
            "status": "current",
            "topic_key": "inferred_perf_priority",
            "days_ago": 8,
            "access_count": 2,
            "statement_source": "ai_inferred",
        },
    ]

    created_map: dict[str, Memory] = {}
    for spec in mem_specs:
        ts = now - timedelta(days=spec["days_ago"])
        m = Memory(
            user_id=user.id,
            content=spec["content"],
            category=spec["category"],
            entities=spec["entities"],
            importance_score=spec["importance"],
            confidence_score=spec["confidence"],
            statement_source=spec.get("statement_source", "user_direct"),
            source_conversation_id=spec["conv"].id,
            source_conversation_refs=[{"conversation_id": spec["conv"].id, "title": spec["conv"].title, "timestamp": ts.isoformat()}],
            status=spec["status"],
            topic_key=spec["topic_key"],
            access_count=spec["access_count"],
            last_accessed_at=now - timedelta(days=max(0, spec["days_ago"] - 2)),
            is_demo=True,
            extra_metadata={"demo_seed": True},
            created_at=ts,
            updated_at=ts,
        )
        db.add(m)
        db.flush()

        vec = embedder.embed(f"{m.content} {' '.join(m.entities)}")
        vector_store.upsert(
            memory_id=m.memory_id,
            user_id=user.id,
            vector=vec,
            payload={"category": m.category, "status": m.status, "topic_key": m.topic_key},
            db=db,
        )
        db.add(
            MemoryHistory(
                memory_id=m.memory_id,
                user_id=user.id,
                change_type="created",
                previous_content=None,
                new_content=m.content,
                previous_status=None,
                new_status=m.status,
                note="Seeded realistic demo memory record.",
                created_at=ts,
            )
        )
        sync_memory_to_graph(db, m)
        created_map[spec["key"]] = m

    # Temporal link: Java -> C++
    old_cp = created_map["cp_java"]
    new_cp = created_map["cp_cpp"]
    old_cp.superseded_by_id = new_cp.memory_id
    new_cp.supersedes_id = old_cp.memory_id
    db.add(
        MemoryRelation(
            user_id=user.id,
            source_memory_id=old_cp.memory_id,
            target_memory_id=new_cp.memory_id,
            relation_type="update",
            reason="Temporal switch detected (java → c++).",
            confidence=0.92,
            created_at=now - timedelta(days=12),
        )
    )
    link_temporal_update_in_graph(db, old_cp, new_cp)

    # Open Contradiction: Docker Compose vs Kubernetes
    c_doc = created_map["deploy_docker"]
    c_k = created_map["deploy_k8s"]
    db.add(
        Contradiction(
            user_id=user.id,
            existing_memory_id=c_doc.memory_id,
            new_memory_id=c_k.memory_id,
            classification="contradiction",
            reason="Conflicting deployment strategy: Docker Compose (single-node) vs Kubernetes (production).",
            confidence=0.84,
            status="open",
            created_at=now - timedelta(days=5),
        )
    )
    db.add(
        MemoryRelation(
            user_id=user.id,
            source_memory_id=c_doc.memory_id,
            target_memory_id=c_k.memory_id,
            relation_type="contradiction",
            reason="Conflicting deployment strategy preference.",
            confidence=0.84,
            created_at=now - timedelta(days=5),
        )
    )

    # Seed modest historical retrieval logs so Analytics/Overview charts show real DB rows
    sample_logs = [
        ("Let's continue my CCTV project", [created_map["cctv_main"].memory_id, created_map["cctv_api"].memory_id], ["CCTV"], 1, 14.2),
        ("What language do I use for competitive programming?", [created_map["cp_cpp"].memory_id, created_map["cp_java"].memory_id], ["competitive programming", "C++"], 12, 18.7),
        ("Remind me of my database preference", [created_map["db_pg"].memory_id], ["PostgreSQL"], 18, 9.4),
        ("How should we deploy the CCTV backend?", [created_map["deploy_docker"].memory_id, created_map["deploy_k8s"].memory_id, created_map["cctv_api"].memory_id], ["CCTV", "Docker Compose"], 4, 21.1),
        ("YOLOv8 optimization goals", [created_map["goal_benchmark"].memory_id, created_map["cctv_main"].memory_id], ["YOLOv8", "CCTV"], 2, 12.8),
    ]
    for q_text, mids, ents, d_ago, lat in sample_logs:
        db.add(
            RetrievalLog(
                user_id=user.id,
                conversation_id=c_day30.id,
                query=q_text,
                expanded_queries=[q_text],
                entities_detected=ents,
                retrieved_memory_ids=mids,
                result_count=len(mids),
                vector_hit_count=len(mids) + 2,
                bm25_hit_count=len(mids) + 1,
                graph_hit_count=1,
                latency_ms=lat,
                succeeded=True,
                provider_mode="demo-seed",
                created_at=now - timedelta(days=d_ago),
            )
        )

    db.commit()
    return {"conversations": 6, "memories": len(mem_specs), "contradictions": 1}


def ensure_demo_account(db: Session) -> None:
    settings = get_settings()
    if not settings.seed_demo_account:
        return
    user = db.query(User).filter(User.email == settings.demo_email.lower()).first()
    if not user:
        user = User(
            email=settings.demo_email.lower(),
            full_name="Demo Engineer",
            hashed_password=hash_password(settings.demo_password),
            is_active=True,
            is_demo=True,
        )
        db.add(user)
        db.flush()
        db.add(UserSettings(user_id=user.id))
        db.commit()
        db.refresh(user)
    seed_demo_data_for_user(db, user)
