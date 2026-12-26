"""Service metadata and health check endpoints."""

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.models.schemas import HealthResponse, RootResponse

router = APIRouter(tags=["system"])


@router.get("/", response_model=RootResponse, summary="API Root")
async def read_root(settings: Settings = Depends(get_settings)) -> RootResponse:
    """Return basic service information."""
    return RootResponse(
        name=settings.app_name,
        version=settings.app_version,
        docs_url=None if settings.is_production else "/docs",
    )


@router.get("/health", response_model=HealthResponse, summary="Health Check")
async def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return current API health status."""
    return HealthResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )
