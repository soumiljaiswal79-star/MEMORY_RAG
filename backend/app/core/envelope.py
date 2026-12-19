import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.core.status import integration_registry


def make_meta(request_id: str | None = None, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "request_id": request_id or str(uuid.uuid4()),
        "mode": integration_registry.summary(),
        "has_mocked_services": integration_registry.any_mocked(),
    }
    if extra:
        meta.update(extra)
    return meta


def ok_response(data: Any = None, status_code: int = 200, request_id: str | None = None, extra_meta: dict[str, Any] | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=jsonable_encoder(
            {
                "success": True,
                "data": data,
                "error": None,
                "meta": make_meta(request_id=request_id, extra=extra_meta),
            }
        ),
    )


def error_response(
    code: str,
    message: str,
    status_code: int = 400,
    details: Any = None,
    request_id: str | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=jsonable_encoder(
            {
                "success": False,
                "data": None,
                "error": {
                    "code": code,
                    "message": message,
                    "details": details,
                },
                "meta": make_meta(request_id=request_id),
            }
        ),
    )
