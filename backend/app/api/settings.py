from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.envelope import ok_response
from app.core.status import integration_registry
from app.database.session import get_db
from app.models.settings import UserSettings
from app.models.user import User
from app.schemas import SettingsUpdateRequest

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _get_or_create(db: Session, user_id: str) -> UserSettings:
    s = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
    if not s:
        app_cfg = get_settings()
        s = UserSettings(
            user_id=user_id,
            top_k=app_cfg.default_top_k,
            similarity_threshold=app_cfg.default_similarity_threshold,
            graph_hops=app_cfg.default_graph_hops,
            importance_threshold=app_cfg.default_importance_threshold,
        )
        db.add(s)
        db.commit()
        db.refresh(s)
    return s


@router.get("")
def get_user_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_cfg = get_settings()
    s = _get_or_create(db, current_user.id)
    # API keys are NEVER returned to frontend — only boolean presence flags.
    return ok_response(
        data={
            "preferences": {
                "llm_provider": s.llm_provider,
                "llm_model": s.llm_model,
                "top_k": s.top_k,
                "similarity_threshold": s.similarity_threshold,
                "graph_hops": s.graph_hops,
                "extraction_enabled": s.extraction_enabled,
                "importance_threshold": s.importance_threshold,
                "temporal_detection_enabled": s.temporal_detection_enabled,
                "contradiction_detection_enabled": s.contradiction_detection_enabled,
                "auto_consolidate": s.auto_consolidate,
                "updated_at": s.updated_at.isoformat(),
            },
            "providers_configured": {
                "gemini": bool(app_cfg.gemini_api_key),
                "openai": bool(app_cfg.openai_api_key),
                "qdrant": bool(app_cfg.qdrant_url),
                "neo4j": bool(app_cfg.neo4j_uri and app_cfg.neo4j_password),
                "postgresql": bool(app_cfg.database_url and app_cfg.database_url.startswith("postgres")),
            },
            "integrations": integration_registry.all_dicts(),
            "env_defaults": {
                "gemini_model": app_cfg.gemini_model,
                "openai_model": app_cfg.openai_model,
                "embedding_model": app_cfg.embedding_model,
                "reranker_model": app_cfg.reranker_model,
            },
        }
    )


@router.put("")
def update_user_settings(
    payload: SettingsUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = _get_or_create(db, current_user.id)
    for field_name, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(s, field_name, value)
    s.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(s)

    return ok_response(
        data={
            "preferences": {
                "llm_provider": s.llm_provider,
                "llm_model": s.llm_model,
                "top_k": s.top_k,
                "similarity_threshold": s.similarity_threshold,
                "graph_hops": s.graph_hops,
                "extraction_enabled": s.extraction_enabled,
                "importance_threshold": s.importance_threshold,
                "temporal_detection_enabled": s.temporal_detection_enabled,
                "contradiction_detection_enabled": s.contradiction_detection_enabled,
                "auto_consolidate": s.auto_consolidate,
                "updated_at": s.updated_at.isoformat(),
            }
        }
    )
