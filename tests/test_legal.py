"""공개 베타의 법적 화면: 개인정보 처리방침 · 이용약관 · 가입 동의 · 바닥글 링크 · 화면 요청의 오류 안내."""

import re

from sqlalchemy import select

from app.core.config import get_settings
from app.models import SignupVerification, User
from tests.conftest import SENT_CODES, csrf_of
from tests.test_api import upstream

EMAIL = "legal@example.com"


def _form(token: str, **extra) -> dict:
    pw = "pass" + "word123"  # 테스트용 더미(conftest.signup 과 같은 값) — 비밀 키 검사가 실제 키로 오인하지 않게
    return {"nickname": "독자", "email": EMAIL, "password": pw, "password_confirm": pw, "csrf": token} | extra


async def test_privacy_policy_lists_what_the_law_asks(api, monkeypatch):
    monkeypatch.setenv("CONTACT_EMAIL", "help@example.com")
    monkeypatch.setenv("PRIVACY_OFFICER", "김예준")
    get_settings.cache_clear()
    async with api(upstream) as c:
        r = await c.get("/privacy")
    assert r.status_code == 200
    html = r.text
    # 개인정보 보호법 제30조 · 시행령 제31조의 필수 항목
    for must in ("처리 목적", "처리하는 항목", "보유", "파기", "처리 위탁", "국외 이전", "정보주체", "안전성"):
        assert must in html, must
    assert "만 14세" in html
    assert "김예준" in html and "help@example.com" in html
    assert "Vercel" in html and "Neon" in html


async def test_privacy_policy_mentions_ai_only_when_ai_is_on(api, monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "")
    get_settings.cache_clear()
    async with api(upstream) as c:
        off = (await c.get("/privacy")).text
    assert "AI 기능은 지금 꺼져 있어요" in off
    assert "AI 서비스 제공자" not in off

    monkeypatch.setenv("AI_PROVIDER", "openai_compat")
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setenv("AI_BASE_URL", "https://api.openai.com/v1")
    get_settings.cache_clear()
    async with api(upstream) as c:
        on = (await c.get("/privacy")).text
    assert "AI 서비스 제공자" in on and "api.openai.com" in on


async def test_terms_include_takedown_and_copyright_procedures(api):
    async with api(upstream) as c:
        r = await c.get("/terms")
    assert r.status_code == 200
    html = r.text
    assert "만 14세" in html
    assert "임시조치" in html and "30일" in html  # 정보통신망법 제44조의2
    assert "저작권" in html and "재개" in html  # 저작권법 제103조
    assert 'href="/privacy"' in html


async def test_public_footer_links_policy_terms_and_contact(api):
    async with api(upstream) as c:
        for path in ("/", "/guide", "/docs"):
            html = (await c.get(path)).text
            assert 'href="/privacy"' in html and 'href="/terms"' in html, path
            assert "mailto:" in html, path


async def test_signup_page_links_documents_and_asks_two_checks(api):
    async with api(upstream) as c:
        html = (await c.get("/signup")).text
    assert re.search(r'<input[^>]+name="agree"[^>]+type="checkbox"|<input[^>]+type="checkbox"[^>]+name="agree"', html)
    assert re.search(r'<input[^>]+name="age14"|<input[^>]+type="checkbox"[^>]+name="age14"', html)
    assert 'href="/terms"' in html and 'href="/privacy"' in html
    assert "로그인과 인증에만" not in html  # 실제 쓰임과 다른 약속은 지운다


async def test_signup_needs_both_checks(api, session_factory):
    async with api(upstream) as c:
        token = await csrf_of(c)
        r = await c.post("/signup", data=_form(token))
        assert r.status_code == 200 and "동의해 주세요" in r.text and "만 14세 이상만" in r.text
        r = await c.post("/signup", data=_form(token, agree="on"))
        assert r.status_code == 200 and "만 14세 이상만" in r.text and "동의해 주세요" not in r.text
    async with session_factory() as s:
        assert (await s.scalars(select(SignupVerification))).first() is None


async def test_consent_is_recorded_on_the_account(api, session_factory):
    async with api(upstream) as c:
        token = await csrf_of(c)
        r = await c.post("/signup", data=_form(token, agree="on", age14="on"))
        assert r.status_code == 303 and r.headers["location"] == "/signup/verify"
        r = await c.post("/signup/verify", data={"code": SENT_CODES[EMAIL], "csrf": token})
        assert r.status_code == 303
    async with session_factory() as s:
        user = await s.scalar(select(User).where(User.email == EMAIL))
    consent = (user.settings or {}).get("consent")
    assert consent and consent["age14"] is True and consent["version"] and consent["at"] > 0


async def test_settings_page_links_policies(api):
    from tests.conftest import signup

    async with api(upstream) as c:
        await signup(c)
        html = (await c.get("/me")).text
    assert 'href="/privacy"' in html and 'href="/terms"' in html


async def test_expired_form_shows_a_page_not_json(api):
    """CSRF가 만료된 폼을 보내면 브라우저에는 안내 화면, 스크립트(fetch)에는 지금처럼 JSON."""
    async with api(upstream) as c:
        await c.get("/signup")
        page = await c.post("/signup", data=_form("stale"), headers={"accept": "text/html,application/xhtml+xml"})
        assert page.status_code == 403 and "text/html" in page.headers["content-type"]
        assert "새로고침" in page.text and '"detail"' not in page.text
        js = await c.post("/signup", data=_form("stale"), headers={"accept": "*/*"})
        assert js.status_code == 403 and js.headers["content-type"].startswith("application/json")


async def test_error_pages_load_the_auth_styles(api):
    async with api(upstream) as c:
        html = (await c.get("/nope-404", headers={"accept": "text/html"})).text
    assert "/static/auth.css" in html


async def test_consent_survives_saving_the_look(api, session_factory):
    """화면 꾸미기를 저장해도 가입 동의 기록(개인정보 보호법상 증빙)은 남는다."""
    from tests.conftest import signup

    async with api(upstream) as c:
        await signup(c, email=EMAIL)
        token = await csrf_of(c, "/me")
        r = await c.put("/api/v1/me/settings", json={"mode": "dark"}, headers={"X-CSRF-Token": token})
        assert r.status_code == 200
    async with session_factory() as s:
        user = await s.scalar(select(User).where(User.email == EMAIL))
    assert user.settings["consent"]["age14"] is True and user.settings["mode"] == "dark"


async def test_rate_limited_page_keeps_retry_after(api, monkeypatch):
    """화면 요청의 429 안내 화면에도 Retry-After가 남는다."""
    from fastapi import HTTPException

    from app import intro

    monkeypatch.setattr(intro, "legal", type("L", (), {"context": staticmethod(lambda: (_ for _ in ()).throw(
        HTTPException(429, "잠시 뒤에 다시 해 주세요", headers={"Retry-After": "42"})))}))
    async with api(upstream) as c:
        r = await c.get("/terms", headers={"accept": "text/html"})
    assert r.status_code == 429 and r.headers.get("retry-after") == "42" and "text/html" in r.headers["content-type"]
