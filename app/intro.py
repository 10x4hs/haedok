"""공개 페이지 — 로그인 없이 누구나 본다: /guide(사용법) · /docs(규칙) · /developers(만든 방법)
· /privacy(개인정보 처리방침) · /terms(이용약관).

/intro(예전 소개 페이지)는 /guide로 옮겼다. 화면의 규칙 숫자는 app/public_facts.py가 코드 상수에서 읽는다.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app import auth, legal, web
from app.core.config import get_settings
from app.public_facts import FACTS

templates = web.templates  # 같은 Jinja 환경(표지·공개 주소·nonce 전역)을 쓴다
router = APIRouter(include_in_schema=False)
# 바닥글·설정의 '문의' 링크 — 설정(CONTACT_EMAIL)을 그릴 때마다 읽는다
templates.env.globals["contact_email"] = lambda: get_settings().contact_email


def _page(request: Request, name: str, current: str, user, **ctx) -> HTMLResponse:
    # 공개 문서라 화면은 늘 같은 어두운 공개용으로 그린다(user=None). 로그인했으면 메뉴만 '앱 열기'로
    return web._render(
        request, name, None, current=current, signed_in=user is not None, facts=FACTS,
        total=len(web.CATALOG), **ctx,
    )


@router.get("/intro")
async def intro() -> RedirectResponse:
    return RedirectResponse("/guide", status_code=308)


@router.get("/guide", response_class=HTMLResponse)
async def guide(request: Request, user=Depends(auth.current_user)) -> HTMLResponse:
    return _page(request, "guide.html", "guide", user)


@router.get("/docs", response_class=HTMLResponse)
async def docs(request: Request, user=Depends(auth.current_user)) -> HTMLResponse:
    return _page(request, "docs.html", "docs", user)


@router.get("/developers", response_class=HTMLResponse)
async def developers(request: Request, user=Depends(auth.current_user)) -> HTMLResponse:
    return _page(request, "developers.html", "developers", user)


@router.get("/privacy", response_class=HTMLResponse)
async def privacy(request: Request, user=Depends(auth.current_user)) -> HTMLResponse:
    return _page(request, "privacy.html", "privacy", user, legal=legal.context())


@router.get("/terms", response_class=HTMLResponse)
async def terms(request: Request, user=Depends(auth.current_user)) -> HTMLResponse:
    return _page(request, "terms.html", "terms", user, legal=legal.context())
