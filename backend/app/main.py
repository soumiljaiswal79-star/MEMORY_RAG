from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api import analytics, auth, chat, contradictions, graph, memories, settings as settings_api, system
from app.core.config import get_settings
from app.core.envelope import error_response
from app.core.logging import configure_logging, get_logger
from app.database.session import get_session_factory, init_db
from app.graph.store import get_graph_store
from app.retrieval.llamaindex_bridge import get_orchestrator
from app.services.demo_seed import ensure_demo_account
from app.services.embedding_provider import get_embedding_provider
from app.services.llm_provider import resolve_llm_provider
from app.services.reranker import get_reranker
from app.services.vector_store import get_vector_store

configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing MemoryRAG backend services...")
    init_db()
    # Probe & register honest statuses for every integration
    get_embedding_provider()
    get_vector_store()
    get_graph_store()
    get_reranker()
    get_orchestrator()
    resolve_llm_provider()

    db = get_session_factory()()
    try:
        ensure_demo_account(db)
    except Exception as exc:
        logger.warning(f"Demo account seeding skipped due to error: {exc}")
    finally:
        db.close()

    yield
    logger.info("MemoryRAG backend shutdown complete.")


def create_app() -> FastAPI:
    cfg = get_settings()
    app = FastAPI(
        title="MemoryRAG API",
        description="An AI That Remembers — Long-term conversational memory engine.",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(HTTPException)
    async def http_exc_handler(request: Request, exc: HTTPException):
        return error_response(
            code=f"HTTP_{exc.status_code}",
            message=str(exc.detail),
            status_code=exc.status_code,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exc_handler(request: Request, exc: RequestValidationError):
        return error_response(
            code="VALIDATION_ERROR",
            message="Request validation failed.",
            status_code=422,
            details=exc.errors(),
        )

    @app.exception_handler(Exception)
    async def generic_exc_handler(request: Request, exc: Exception):
        logger.exception("Unhandled server exception")
        return error_response(
            code="INTERNAL_ERROR",
            message="An internal server error occurred.",
            status_code=500,
        )

    app.include_router(system.router)
    app.include_router(auth.router)
    app.include_router(chat.router)
    app.include_router(memories.router)
    app.include_router(graph.router)
    app.include_router(analytics.router)
    app.include_router(contradictions.router)
    app.include_router(settings_api.router)

    return app


app = create_app()
