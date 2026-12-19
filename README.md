# MemoryRAG — An AI That Remembers.

**MemoryRAG** is a full-stack, long-term conversational memory engine built with **React + TypeScript + Vite + Tailwind + React Flow + Recharts** and **Python FastAPI + Pydantic + SQLAlchemy + Alembic**. It extracts durable memories across conversations, tracks how facts evolve over time, detects contradictions for user resolution, links entities in a knowledge graph, and performs hybrid retrieval (BM25 + vector similarity + cross-encoder reranking + graph expansion).

---

## Honest Runtime Modes (Mock vs Real)

MemoryRAG **never** fakes live LLM inference or database connectivity. Every API response includes a `meta.mode` object and the **Settings** page displays the live status of each subsystem:

| Subsystem | Real Integration | Local Fallback / Mock (when unconfigured) |
| --- | --- | --- |
| **Database** | PostgreSQL (`DATABASE_URL=postgresql+psycopg://...`) | Persistent local SQLite (`memoryrag_local.db`, labelled `fallback`) |
| **LLM Provider** | Google Gemini (`GEMINI_API_KEY`) or OpenAI (`OPENAI_API_KEY`) | `memoryrag-demo-rule-engine` (`mock`, grounded response synthesizer + rule extractor) |
| **Embeddings** | `sentence-transformers` (`BAAI/bge-small-en-v1.5`) or OpenAI | `hash-tfidf-mock` (384-dim deterministic feature-hash vectors) |
| **Vector Store** | Qdrant (`QDRANT_URL=http://localhost:6333`) | `sql-cosine-vector-mock` (persisted in SQL with cosine scan) |
| **Knowledge Graph** | Neo4j (`NEO4J_URI=bolt://localhost:7687`) | `sql-graph-mock` (persisted `graph_nodes` / `graph_edges` tables) |
| **Reranker** | Cross-Encoder (`ms-marco-MiniLM-L-6-v2`) | `lexical-cross-encoder-mock` (overlap + bigram proximity) |
| **Orchestrator** | LlamaIndex (`llama-index-core`) | `native-rrf-orchestrator-mock` (Reciprocal Rank Fusion) |

API keys are read strictly from backend environment variables and **never** returned to the frontend.

---

## Project Structure

```
memoryrag/
├── frontend/               # React + Vite + TS + Tailwind + React Flow + Recharts
│   └── src/ (components, pages, contexts, services, types, utils, __tests__)
├── backend/                # FastAPI + Pydantic + SQLAlchemy + Alembic
│   ├── alembic/            # Database migrations (0001_initial)
│   ├── app/
│   │   ├── api/            # REST endpoints (auth, chat, memories, graph, analytics, contradictions, settings, system)
│   │   ├── core/           # Config, JWT/PBKDF2 security, structured JSON logs, envelope, integration registry
│   │   ├── database/       # SQLAlchemy Base, engine/session, PostgreSQL + SQLite fallback
│   │   ├── models/         # ORM models (strict user_id isolation)
│   │   ├── schemas/        # Pydantic v2 validation schemas
│   │   ├── services/       # LLM/embedding/vector/reranker providers, extraction, consolidation, chat, demo seed
│   │   ├── memory_engine/  # Multi-factor importance scoring, temporal engine, contradiction detection
│   │   ├── retrieval/      # Query analyzer, BM25 Okapi, LlamaIndex RRF bridge, RetrievalService
│   │   ├── graph/          # Neo4j & SQL graph stores + entity/relation sync
│   │   └── evaluation/     # Live benchmark comparing Vector-Only RAG vs Full MemoryRAG
│   └── tests/              # Automated pytest suite
├── docker-compose.yml      # PostgreSQL, Qdrant, Neo4j, backend, frontend
├── .env.example
└── README.md
```

---

## Quick Start on Windows 11 (Local Dev)

### 1. Backend (FastAPI)

```powershell
cd d:\rag\memoryrag\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Optional: copy env file at repo root
Copy-Item ..\.env.example ..\.env

# Run migrations (defaults to memoryrag_local.db when DATABASE_URL is empty)
alembic upgrade head

# Start API server
uvicorn app.main:app --reload --port 8000
```

> **Note for ML packages on Windows:** Installing `sentence-transformers`, `qdrant-client`, `neo4j`, `psycopg[binary]`, and `llama-index-core` (listed in `backend/requirements-ml.txt`) is recommended on Python 3.11–3.13 or inside Docker Compose (Python 3.12).

### 2. Frontend (React + Vite)

Open a second PowerShell window:

```powershell
cd d:\rag\memoryrag\frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser. Vite proxies `/api/*` requests directly to `http://127.0.0.1:8000`.

### 3. Demo Account

On first startup, the backend idempotently seeds a clearly-labelled demo account (`[Demo]` conversations and `Demo Data` badges):
- **Email:** `demo@memoryrag.local`
- **Password:** `MemoryRAG2026!`

It includes the Day 1 → Day 30 CCTV analytics project (`YOLOv8`, `OpenCV`, `FastAPI`, `Redis`), the January → March competitive programming switch (`Java` → `C++`), and an open contradiction (`Docker Compose` vs `Kubernetes`) ready to resolve in **Memory Explorer**.

---

## Full Production Stack with Docker Compose

With Docker Desktop installed on Windows 11:

```powershell
cd d:\rag\memoryrag
Copy-Item .env.example .env
# Edit .env to add GEMINI_API_KEY and/or OPENAI_API_KEY and a strong JWT_SECRET_KEY
docker compose up --build
```

Services:
- Frontend UI: `http://localhost:3000`
- Backend API & OpenAPI docs: `http://localhost:8000/docs`
- PostgreSQL: `localhost:5432`
- Qdrant: `http://localhost:6333/dashboard`
- Neo4j Browser: `http://localhost:7474`

---

## Running Tests

### Backend (pytest)
```powershell
cd d:\rag\memoryrag\backend
.\.venv\Scripts\python -m pytest -v
```

### Frontend (Vitest + TypeScript build)
```powershell
cd d:\rag\memoryrag\frontend
npm test
npm run build
```

---

## REST API Summary

All protected routes require `Authorization: Bearer <JWT>`. All JSON responses follow the envelope `{ "success": bool, "data": ..., "error": ..., "meta": { "timestamp", "request_id", "mode", "has_mocked_services" } }`.

- **Auth:** `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- **Chat:** `POST /api/chat` (supports `stream: true` SSE), `GET /api/conversations`, `GET /api/conversations/{id}`, `PATCH /api/conversations/{id}`, `DELETE /api/conversations/{id}`
- **Memories:** `GET /api/memories`, `POST /api/memories`, `GET /api/memories/{id}`, `PUT /api/memories/{id}`, `DELETE /api/memories/{id}`, `POST /api/memories/search`, `POST /api/memories/consolidate`
- **Graph:** `GET /api/graph`, `GET /api/graph/entity/{id}`
- **Analytics:** `GET /api/analytics/overview`, `GET /api/analytics/memories`, `GET /api/analytics/retrieval`
- **Contradictions:** `GET /api/contradictions`, `POST /api/contradictions/{id}/resolve`
- **Settings:** `GET /api/settings`, `PUT /api/settings`
- **Evaluation & Health:** `POST /api/evaluation/run`, `GET /api/evaluation/latest`, `GET /api/health`
