import logging
import os
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from app import admin, ai_rag, auth, cron, intro, pwa, seo, web
from app import board as board_pages
from app.ai_reader import router as ai_reader_router
from app.ai_shop import router as ai_shop_router
from app.api import books, me, points, social
from app.api import goals as goals_api
from app.chat import ChatMenuDot
from app.chat import router as chat_router
from app.core import assets, csp
from app.core.config import Settings, get_settings
from app.core.logging import request_id_var, setup_logging
from app.db.session import get_session
from app.mileage import router as mileage_router
from app.nav import FeedDot
from app.posts import router as posts_router
from app.services import ai as ai_service

USER_AGENT = "haedok/0.1 (+https://github.com/10x4hs/haedok)"  # Wikimedia는 UA 명시 요구
VERSION = "0.1.0"

_settings = get_settings()
setup_logging(_settings.log_level, _settings.log_json)
log = logging.getLogger("haedok")
access_log = logging.getLogger("haedok.access")

# --- 오류 수집(Sentry): DSN이 있을 때만. 이메일·인증 코드 같은 개인정보는 보내기 전에 지운다 ---
_SCRUB_KEYS = {"email", "code", "password", "password_confirm", "csrf", "to_email", "signup_email"}


def _scrub(obj):
    if isinstance(obj, dict):
        return {k: ("[filtered]" if str(k).lower() in _SCRUB_KEYS else _scrub(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub(v) for v in obj]
    return obj


def scrub_event(event: dict, hint) -> dict:
    for section in ("request", "extra", "contexts", "user"):
        if section in event:
            event[section] = _scrub(event[section])
    return event


if _settings.sentry_dsn:
    import sentry_sdk

    sentry_sdk.init(
        dsn=_settings.sentry_dsn,
        traces_sample_rate=0.1,
        send_default_pii=False,
        before_send=scrub_event,
        release=f"haedok@{VERSION}",
        environment=_settings.vercel_env or "local",
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.database_url.startswith("sqlite"):
        # 임시 배포(서버리스 /tmp SQLite)·로컬 시연용: 테이블이 없으면 만든다. Postgres는 Alembic이 맡는다
        from app import models  # noqa: F401
        from app.db.base import Base
        from app.db.session import engine

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    async with httpx.AsyncClient(
        timeout=settings.http_timeout_seconds,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        app.state.http = client
        yield


# Swagger UI는 /api/docs로 — /docs는 사람이 읽는 규칙 문서(app/intro.py)가 쓴다
app = FastAPI(title="해독(偕讀) API", version=VERSION, lifespan=lifespan, docs_url="/api/docs")
if os.environ.get("VERCEL") and _settings.secret_key == Settings.model_fields["secret_key"].default:
    # 기본 키는 공개 저장소에 있어 누구나 세션 쿠키를 위조할 수 있다
    raise RuntimeError("SECRET_KEY 환경 변수를 설정해야 배포할 수 있어요")
app.add_middleware(FeedDot)  # 피드의 '친구 새 글' 점 — 세션을 읽으므로 SessionMiddleware 안쪽
app.add_middleware(ChatMenuDot)  # 메뉴의 채팅 점 — 세션을 읽으므로 SessionMiddleware 안쪽(먼저 추가)
app.add_middleware(
    SessionMiddleware,
    secret_key=_settings.secret_key,
    session_cookie="session",
    # 서명 유효기간은 '로그인 상태 유지'의 최대치. 유지를 안 고른 세션은 아래 SessionCookieAge가
    # 쿠키 Max-Age를 줄이고, 실제 유휴 만료는 auth.session_uid()가 판단한다
    max_age=auth.REMEMBER_S,
    same_site="lax",
    https_only=_settings.cookie_secure,
)
app.add_middleware(auth.SessionCookieAge, cookie="session")
app.add_middleware(assets.StaticCache)  # /static 캐시 헤더 · Set-Cookie 빼기 — 세션 미들웨어 바깥


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",  # 다른 사이트가 이 앱을 iframe에 넣어 클릭을 가로채지 못하게
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}

# Content-Security-Policy: 요청마다 nonce를 새로 만들어 강제한다(app/core/csp.py).
# 인라인 <script>는 모두 nonce="{{ csp_nonce }}"를 달고, onclick= 같은 인라인 속성은 쓰지 않는다.
CSP_HEADER = csp.header_name(_settings.csp_report_only)
for _env in (web.templates.env, intro.templates.env):
    _env.globals["csp_nonce"] = csp.NonceProxy()


@app.middleware("http")
async def observe_request(request: Request, call_next):
    """요청 id(x-vercel-id 또는 uuid4)를 로그에 묶고, 응답에 x-request-id와 보안 헤더를 단다."""
    rid = request.headers.get("x-vercel-id") or uuid.uuid4().hex
    token = request_id_var.set(rid)
    ai_budget = ai_service.start_budget()  # 이 요청이 AI 에 쓸 시간(app/services/ai.py)
    nonce = csp.new_nonce()
    request.state.csp_nonce = nonce
    nonce_token = csp.csp_nonce_var.set(nonce)
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
    finally:
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        ai_service.end_budget(ai_budget)
        request_id_var.reset(token)
        csp.csp_nonce_var.reset(nonce_token)
        if request.url.path != "/health" and not request.url.path.startswith("/static/"):
            access_log.log(
                logging.WARNING if status >= 500 else logging.INFO,
                "request",
                extra={
                    "request_id": rid,
                    "method": request.method,
                    "path": request.url.path,
                    "status": status,
                    "duration_ms": duration_ms,
                },
            )
    response.headers["x-request-id"] = rid
    for key, value in SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    response.headers.setdefault(CSP_HEADER, csp.policy(nonce))
    if _settings.cookie_secure:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains; preload"
        )
    return response


@app.exception_handler(auth.LoginRequired)
async def to_login(request: Request, exc: auth.LoginRequired) -> RedirectResponse:
    return RedirectResponse(f"/login?next={request.url.path}", status_code=303)


# --- 오류 화면: 화면 요청에는 앱 디자인의 HTML, API·JSON 요청에는 JSON ---
error_templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
error_templates.env.globals["csp_nonce"] = csp.NonceProxy()


def _wants_html(request: Request) -> bool:
    if request.url.path.startswith("/api/"):
        return False
    return "text/html" in request.headers.get("accept", "") or "*/*" in request.headers.get("accept", "")


def _navigating(request: Request) -> bool:
    """브라우저가 화면을 열려고 보낸 요청인가. fetch 기본값(*/*)은 빼서 스크립트는 지금처럼 JSON을 받는다."""
    return not request.url.path.startswith("/api/") and "text/html" in request.headers.get("accept", "")


# 화면 요청에서 난 4xx — 제목은 여기서, 설명은 오류에 담긴 한국어 문구(없으면 기본 문구)
ERROR_TITLES = {
    400: ("요청을 이해하지 못했어요", "입력한 내용을 확인하고 다시 시도해 주세요"),
    403: ("이 요청은 처리할 수 없어요", "화면을 오래 열어 두었거나 권한이 없어요. 새로고침해 주세요"),
    405: ("이 주소는 그렇게 열 수 없어요", "처음 화면에서 다시 시작해 주세요"),
    413: ("파일이 너무 커요", "더 작은 파일로 다시 시도해 주세요"),
    422: ("입력한 내용을 확인해 주세요", "빠졌거나 형식이 맞지 않는 칸이 있어요"),
    429: ("잠시 뒤에 다시 해 주세요", "짧은 시간에 너무 많이 요청했어요"),
}


def _same_site_back(request: Request) -> str | None:
    """돌아갈 곳: 같은 사이트의 이전 화면만."""
    ref = request.headers.get("referer", "")
    host = request.headers.get("host", "")
    if ref and host and ref.split("/")[2:3] == [host] and not ref.endswith(request.url.path):
        return ref
    return None


def _error_page(
    request: Request, status: int, message: str | None = None, headers: dict | None = None
) -> HTMLResponse:
    from app.core import appearance

    ctx = {"look": appearance.resolve(None), "user": None, "csrf": "", "path": request.url.path}
    name = f"errors/{status}.html" if status in (404, 500) else "errors/4xx.html"
    if name == "errors/4xx.html":
        heading, default = ERROR_TITLES.get(status, ERROR_TITLES[400])
        back = _same_site_back(request)
        ctx |= {"status": status, "heading": heading, "message": message or default, "back": back}
    ctx["request_id"] = request_id_var.get() or request.headers.get("x-vercel-id") or ""
    # 500 화면은 미들웨어 바깥(ServerErrorMiddleware)에서 그려지므로 nonce와 헤더를 여기서 직접 맞춘다
    nonce = getattr(request.state, "csp_nonce", None) or csp.new_nonce()
    token = csp.csp_nonce_var.set(nonce)
    try:
        response = error_templates.TemplateResponse(request, name, ctx, status_code=status)
    finally:
        csp.csp_nonce_var.reset(token)
    response.headers[CSP_HEADER] = csp.policy(nonce)
    for key, value in (headers or {}).items():  # Retry-After(429) · Allow(405)
        response.headers[key] = value
    return response


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404 and _wants_html(request):
        return _error_page(request, 404)
    if exc.status_code in ERROR_TITLES and _navigating(request):
        # 앱이 던지는 오류 문구는 한국어 안내다. 영어 기본 문구(Not Found 등)는 화면에 내보내지 않는다
        detail = exc.detail if isinstance(exc.detail, str) and not exc.detail.isascii() else None
        return _error_page(request, exc.status_code, detail, getattr(exc, "headers", None))
    headers = getattr(exc, "headers", None)
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    """폼 칸이 빠진 화면 요청은 안내 화면, 나머지(API·fetch)는 FastAPI 기본 JSON."""
    if _navigating(request):
        return _error_page(request, 422)
    return await request_validation_exception_handler(request, exc)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    """예외 내용은 로그(와 Sentry)에만 남기고 화면에는 절대 내보내지 않는다."""
    log.exception("unhandled error on %s %s", request.method, request.url.path)
    if _wants_html(request):
        return _error_page(request, 500)
    return JSONResponse({"detail": "서버에 문제가 생겼어요. 잠시 뒤 다시 시도해 주세요"}, status_code=500)


app.include_router(books.router)
app.include_router(me.router)
app.include_router(points.router)
app.include_router(social.router)
app.include_router(goals_api.router)
app.include_router(web.router)
app.include_router(admin.router)
app.include_router(board_pages.router)
app.include_router(mileage_router)
app.include_router(intro.router)
app.include_router(pwa.router)
app.include_router(seo.router)
app.include_router(chat_router)
app.include_router(posts_router)
app.include_router(ai_rag.router)
app.include_router(ai_shop_router)
app.include_router(ai_reader_router)
app.include_router(cron.router)
error_templates.env.globals["static_url"] = assets.static_url  # 오류 화면도 base.html을 그린다
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.get("/health")
async def health(session: AsyncSession = Depends(get_session)) -> JSONResponse:
    """DB에 SELECT 1이 닿으면 200, 아니면 503 — Vercel·외부 모니터가 본다."""
    body = {"status": "ok", "db": "ok", "version": VERSION}
    try:
        await session.execute(text("SELECT 1"))
    except Exception as e:  # noqa: BLE001 — 어떤 DB 오류든 503으로
        log.warning("health: db check failed: %s", type(e).__name__)
        body |= {"status": "degraded", "db": "error"}
        return JSONResponse(body, status_code=503)
    return JSONResponse(body)
