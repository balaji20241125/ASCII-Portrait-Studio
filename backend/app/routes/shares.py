"""Public sharing and cloud storage routes backed by Supabase."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.rate_limit import get_client_ip, rate_limiter
from app.models.schemas import (
    PublicShareResponse,
    ShareCreateRequest,
    ShareCreateResponse,
    ShareDeleteResponse,
    ShareStatusResponse,
)
from app.services.share_service import ShareService, ShareServiceError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/shares", tags=["sharing"])


def get_share_service(settings: Settings = Depends(get_settings)) -> ShareService:
    """Dependency provider for ShareService (easy to override in tests)."""
    return ShareService(settings=settings)


@router.get("/status", response_model=ShareStatusResponse, summary="Sharing Configuration Status")
async def share_status(settings: Settings = Depends(get_settings)) -> ShareStatusResponse:
    """Indicate whether Supabase sharing is configured without exposing credentials."""
    return ShareStatusResponse(
        configured=settings.supabase_configured,
        max_share_size_mb=settings.max_share_size_mb,
    )


@router.post("", response_model=ShareCreateResponse, status_code=201, summary="Create Public Share")
async def create_share(
    payload: ShareCreateRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    service: ShareService = Depends(get_share_service),
) -> ShareCreateResponse:
    """Upload generated ASCII PNG artwork to Supabase Storage and return a public share URL."""
    allowed, retry_after = rate_limiter.check(
        scope="share_create",
        client_key=get_client_ip(request, settings),
        limit=settings.share_rate_limit_per_minute,
        window_seconds=60,
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "rate_limited",
                "message": "Too many share requests. Please wait a moment and try again.",
            },
            headers={"Retry-After": str(retry_after)},
        )

    try:
        return await run_in_threadpool(service.create_share, payload)
    except ShareServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.error_code, "message": exc.message},
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error creating public share")
        raise HTTPException(
            status_code=500,
            detail={
                "code": "internal_error",
                "message": "An unexpected error occurred while creating the share link.",
            },
        ) from exc


@router.get("/{share_id}", response_model=PublicShareResponse, summary="Get Public Share")
async def get_share(
    share_id: str,
    service: ShareService = Depends(get_share_service),
) -> PublicShareResponse:
    """Retrieve a publicly shared ASCII portrait by its unique share_id."""
    try:
        return await run_in_threadpool(service.get_public_share, share_id)
    except ShareServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.error_code, "message": exc.message},
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error fetching public share")
        raise HTTPException(
            status_code=500,
            detail={
                "code": "internal_error",
                "message": "An unexpected error occurred while loading the shared portrait.",
            },
        ) from exc


@router.delete("/{share_id}", response_model=ShareDeleteResponse, summary="Delete Shared Portrait")
async def delete_share(
    share_id: str,
    request: Request,
    x_delete_token: Optional[str] = Header(default=None, alias="X-Delete-Token"),
    settings: Settings = Depends(get_settings),
    service: ShareService = Depends(get_share_service),
) -> ShareDeleteResponse:
    """Delete a shared portrait using its unique creator deletion token."""
    allowed, retry_after = rate_limiter.check(
        scope="share_delete",
        client_key=get_client_ip(request, settings),
        limit=settings.delete_rate_limit_per_minute,
        window_seconds=60,
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "rate_limited",
                "message": "Too many delete attempts. Please wait a moment and try again.",
            },
            headers={"Retry-After": str(retry_after)},
        )

    try:
        return await run_in_threadpool(service.delete_share, share_id, x_delete_token)
    except ShareServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.error_code, "message": exc.message},
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error deleting public share")
        raise HTTPException(
            status_code=500,
            detail={
                "code": "internal_error",
                "message": "An unexpected error occurred while deleting the shared portrait.",
            },
        ) from exc
