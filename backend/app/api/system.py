from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.envelope import ok_response
from app.core.status import integration_registry
from app.database.session import get_db
from app.evaluation.evaluator import run_evaluation
from app.models.analytics import EvaluationRun
from app.models.user import User
from app.services.demo_seed import seed_demo_data_for_user

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health():
    return ok_response(
        data={
            "status": "ok",
            "service": "MemoryRAG API",
            "has_mocked_services": integration_registry.any_mocked(),
            "integrations": integration_registry.all_dicts(),
        }
    )


@router.post("/evaluation/run")
def trigger_evaluation(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = run_evaluation(db, current_user.id)
    return ok_response(data=result)


@router.get("/evaluation/latest")
def get_latest_evaluation(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(EvaluationRun)
        .filter(EvaluationRun.user_id == current_user.id)
        .order_by(EvaluationRun.created_at.desc())
        .first()
    )
    if not row:
        return ok_response(data={"latest": None})
    return ok_response(
        data={
            "latest": {
                "id": row.id,
                "run_mode": row.run_mode,
                "dataset_size": row.dataset_size,
                "metrics_vector_only": row.metrics_vector_only,
                "metrics_memoryrag": row.metrics_memoryrag,
                "case_results": row.case_results,
                "notes": row.notes,
                "created_at": row.created_at.isoformat(),
            }
        }
    )


@router.post("/demo/seed")
def seed_my_demo(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    counts = seed_demo_data_for_user(db, current_user)
    return ok_response(data={"seeded": counts, "is_demo": True})
