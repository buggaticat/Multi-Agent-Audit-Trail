from __future__ import annotations

from fastapi import APIRouter

from backend.api.dashboard import router as dashboard_router
from backend.api.logs import router as logs_router

router = APIRouter(prefix="/api", tags=["observability"])
router.include_router(logs_router)
router.include_router(dashboard_router)
