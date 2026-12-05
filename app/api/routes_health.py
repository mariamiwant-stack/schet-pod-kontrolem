# FILE: app/api/routes_health.py
# PURPOSE: Health-check.
# INPUT: нет
# OUTPUT: 200 и версия
# DEPENDS: fastapi
# ACCEPTANCE: GET /health возвращает ok
# TODO-VERIFY: нет

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": "0.1.0"}