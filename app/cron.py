"""매일 도는 정리 작업 — Vercel Cron이 GET /internal/cron/purge 를 부른다(vercel.json crons).

Vercel은 CRON_SECRET 환경 변수 값을 'Authorization: Bearer <값>' 헤더로 보낸다
(https://vercel.com/docs/cron-jobs/manage-cron-jobs#securing-cron-jobs).
CRON_SECRET이 비어 있으면 이 주소는 없는 것처럼 404, 헤더가 다르면 401.
"""

import datetime as dt
import hmac
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.session import get_session
from app.services import retention

router = APIRouter(prefix="/internal/cron", include_in_schema=False)
log = logging.getLogger("haedok.cron")


def _check_secret(request: Request, settings: Settings) -> None:
    if not settings.cron_secret:
        raise HTTPException(404)
    given = request.headers.get("authorization", "").encode()
    if not hmac.compare_digest(given, f"Bearer {settings.cron_secret}".encode()):
        raise HTTPException(401)


@router.get("/purge")
async def purge(
    request: Request,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    _check_secret(request, settings)
    counts = await retention.purge(session, dt.datetime.now(dt.UTC))
    log.info("retention purge", extra={"deleted": counts})
    return JSONResponse({"ok": True, "deleted": counts}, headers={"Cache-Control": "no-store"})
