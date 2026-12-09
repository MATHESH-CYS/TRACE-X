from fastapi import APIRouter, Depends, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.common import HealthResponse
from app.utils.datetime_utils import utc_now

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, summary="Health & DB readiness check")
def health_check(db: Session = Depends(get_db)) -> HealthResponse | JSONResponse:
    """Verify the FastAPI service is running and SQLite connectivity succeeds."""
    settings = get_settings()
    timestamp = utc_now()

    try:
        db.execute(text("SELECT 1"))
        return HealthResponse(
            status="healthy",
            service=settings.APP_NAME,
            version=settings.APP_VERSION,
            database="connected",
            timestamp=timestamp,
        )
    except Exception:
        degraded = HealthResponse(
            status="degraded",
            service=settings.APP_NAME,
            version=settings.APP_VERSION,
            database="disconnected",
            timestamp=timestamp,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=jsonable_encoder(degraded),
        )
