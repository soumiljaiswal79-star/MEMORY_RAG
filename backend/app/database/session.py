from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.status import ComponentStatus, integration_registry
from app.database.base import Base

logger = get_logger(__name__)

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def _build_engine() -> Engine:
    settings = get_settings()
    if settings.database_url:
        try:
            connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {"connect_timeout": 4}
            eng = create_engine(settings.database_url, pool_pre_ping=True, connect_args=connect_args)
            with eng.connect() as conn:
                conn.execute(text("SELECT 1"))
            is_pg = settings.database_url.startswith("postgres")
            integration_registry.register(
                ComponentStatus(
                    name="database",
                    mode="real" if is_pg else "fallback",
                    provider="postgresql" if is_pg else "sqlite",
                    connected=True,
                    detail="Connected to configured database URL." if is_pg else "Using local SQLite database file.",
                    setup_hint="" if is_pg else "Set DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/memoryrag to use PostgreSQL.",
                )
            )
            return eng
        except Exception as exc:
            logger.warning(f"Primary DATABASE_URL unreachable: {exc}")
            if not settings.allow_sqlite_fallback:
                integration_registry.register(
                    ComponentStatus(
                        name="database",
                        mode="real",
                        provider="postgresql",
                        connected=False,
                        detail=f"Connection failed: {exc}",
                        setup_hint="Ensure PostgreSQL is running and DATABASE_URL is valid.",
                    )
                )
                raise

    # Local SQLite fallback so the app stays runnable while clearly labelled
    eng = create_engine(
        settings.sqlite_fallback_url,
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    integration_registry.register(
        ComponentStatus(
            name="database",
            mode="fallback",
            provider="sqlite-local",
            connected=True,
            detail="PostgreSQL not configured or unreachable. Using persistent local SQLite fallback.",
            setup_hint="Start PostgreSQL via Docker Compose and set DATABASE_URL=postgresql+psycopg://memoryrag:memoryrag@localhost:5432/memoryrag.",
        )
    )
    return eng


def init_db() -> None:
    global _engine, _SessionLocal
    # Ensure all models are imported before creating metadata
    from app import models  # noqa: F401

    _engine = _build_engine()
    _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine)
    Base.metadata.create_all(bind=_engine)


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        init_db()
    assert _engine is not None
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _SessionLocal
    if _SessionLocal is None:
        init_db()
    assert _SessionLocal is not None
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
