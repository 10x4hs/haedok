"""남용 상한 — 이메일 하나에 IP와 상관없는 로그인 상한, 하루 업로드·책 가져오기 수, 한 줄 반응 속도."""

import re

import pytest
from sqlalchemy import select

from app import auth
from app.core import ratelimit
from app.models import User
from app.services import books as book_service
from app.services import social
from tests.conftest import csrf_of, read_chunk, signup
from tests.test_api import upstream
from tests.test_uploads import BODY, _upload

EMAIL = "target@example.com"


def token_of(html: str) -> str:
    return re.search(r'<meta name="csrf" content="([^"]+)"', html).group(1)


def test_limits_are_named_and_sensible():
    assert (ratelimit.LOGIN_EMAIL_LIMIT, ratelimit.LOGIN_EMAIL_WINDOW_S) == (30, 3600)
    assert (book_service.UPLOAD_DAILY_LIMIT, book_service.IMPORT_DAILY_LIMIT) == (10, 30)
    assert book_service.DAY_S == 86_400
    assert (social.REACTION_LIMIT, social.REACTION_WINDOW_S) == (30, 600)


async def _login(c, token: str, password: str, ip: str):
    return await c.post(
        "/login",
        data={"email": EMAIL, "password": password, "csrf": token},
        headers={"x-forwarded-for": ip},
    )


async def test_login_failures_for_one_email_are_capped_across_ips(api, monkeypatch):
    monkeypatch.setattr(ratelimit, "LOGIN_EMAIL_LIMIT", 3)
    async with api(upstream) as c:
        await signup(c, email=EMAIL)
        c.cookies.clear()
        token = await csrf_of(c, "/login")
        for i in range(3):  # IP마다 한 번씩 — 이메일+IP 상한(10번)에는 걸리지 않는다
            r = await _login(c, token, "wrongpass1", f"198.51.100.{i}")
            assert r.status_code == 200 and "맞지 않아요" in r.text
        blocked = await _login(c, token, "password123", "198.51.100.99")
        assert blocked.status_code == 429 and "1시간 뒤에" in blocked.text  # 맞는 비밀번호여도 멈춘다
        other = await c.post(  # 다른 이메일은 같은 IP에서도 그대로
            "/login",
            data={"email": "nobody@example.com", "password": "x" * 8, "csrf": token},
            headers={"x-forwarded-for": "198.51.100.99"},
        )
        assert other.status_code == 200


async def test_successful_logins_do_not_count_toward_the_email_cap(api, monkeypatch):
    monkeypatch.setattr(ratelimit, "LOGIN_EMAIL_LIMIT", 2)
    async with api(upstream) as c:
        await signup(c, email=EMAIL)
        for i in range(4):
            c.cookies.clear()
            token = await csrf_of(c, "/login")
            assert (await _login(c, token, "password123", f"203.0.113.{i}")).status_code == 303


async def test_password_reset_lifts_the_email_cap(api, session_factory, monkeypatch):
    """괴롭히려고 남의 이메일로 일부러 틀려도, 본인은 재설정 코드로 바로 들어올 수 있다."""
    monkeypatch.setattr(ratelimit, "LOGIN_EMAIL_LIMIT", 1)
    async with api(upstream) as c:
        await signup(c, email=EMAIL)
        c.cookies.clear()
        token = await csrf_of(c, "/login")
        await _login(c, token, "wrongpass1", "198.51.100.1")
        assert (await _login(c, token, "password123", "198.51.100.2")).status_code == 429
        async with session_factory() as s:
            user = await s.scalar(select(User).where(User.email == EMAIL))
            await auth.finish_reset(s, user, "brandnew123")
        assert (await _login(c, token, "brandnew123", "198.51.100.3")).status_code == 303


async def test_uploads_are_capped_per_user_per_day(api, monkeypatch):
    monkeypatch.setattr(book_service, "UPLOAD_DAILY_LIMIT", 2)
    async with api(upstream) as c, api(upstream) as other:
        await signup(c, email=EMAIL)
        await signup(other, email="other@example.com")
        for i in range(2):
            files = {"file": (f"일기{i}.txt", f"{BODY}{i}".encode(), "text/plain")}
            assert (await _upload(c, files)).status_code == 303
        r = await _upload(c, {"file": ("일기9.txt", f"{BODY}9".encode(), "text/plain")})
        assert r.status_code == 429 and "내일 다시" in r.text
        ok = await _upload(other, {"file": ("남.txt", BODY.encode(), "text/plain")})
        assert ok.status_code == 303  # 사람마다 따로 센다


async def test_new_book_imports_are_capped_per_user_per_day(api, monkeypatch):
    monkeypatch.setattr(book_service, "IMPORT_DAILY_LIMIT", 2)
    async with api(upstream) as c:
        await signup(c, email=EMAIL)
        h = {"X-CSRF-Token": token_of((await c.get("/")).text)}

        async def imp(title: str):
            return await c.post("/api/v1/books/import", json={"source": "wikisource", "external_id": title}, headers=h)

        assert (await imp("첫책")).status_code == 200
        assert (await c.get("/open/wikisource/둘째책")).status_code == 303
        over = await imp("셋째책")
        assert over.status_code == 429 and "내일 다시" in over.json()["detail"]
        assert (await c.get("/open/wikisource/넷째책")).status_code == 429
        # 이미 가져온 책을 다시 여는 것은 세지 않는다(외부 호출 · 저장이 없다)
        assert (await imp("첫책")).status_code == 200
        assert (await c.get("/open/wikisource/둘째책")).status_code == 303


async def test_reactions_are_rate_limited(api, clock, monkeypatch):
    monkeypatch.setattr(social, "REACTION_LIMIT", 2)
    async with api(upstream) as c:
        await signup(c, email=EMAIL)
        h = token_of((await c.get("/")).text)
        book = (
            await c.post(
                "/api/v1/books/import",
                json={"source": "wikisource", "external_id": "긴글"},
                headers={"X-CSRF-Token": h},
            )
        ).json()
        await read_chunk(c, book["id"], 0, h, clock)

        async def react():
            return await c.post(
                f"/api/v1/books/{book['id']}/reactions",
                json={"chunk_index": 0, "anchor": 0, "emoji": "👏"},
                headers={"X-CSRF-Token": h},
            )

        assert [(await react()).status_code for _ in range(2)] == [201, 201]
        r = await react()
    assert r.status_code == 429 and "10분 뒤에" in r.json()["detail"]


@pytest.mark.parametrize("email", [EMAIL, " Target@Example.com "])
async def test_account_deletion_forgets_the_email_login_key(session_factory, email):
    async with session_factory() as s:
        await ratelimit.login_failed(s, email)
        await ratelimit.forget_email(s, EMAIL)
        await s.commit()
        assert (await s.scalars(select(ratelimit.rate_limits.c.key))).all() == []


async def test_known_device_still_logs_in_when_someone_fills_the_email_cap(api, monkeypatch):
    """남이 내 이메일로 일부러 틀려 상한을 채워도, 전에 로그인했던 내 기기는 들어올 수 있다(OWASP 기기 쿠키)."""
    monkeypatch.setattr(ratelimit, "LOGIN_EMAIL_LIMIT", 2)
    async with api(upstream) as me, api(upstream) as attacker:
        await signup(me, email=EMAIL)
        me.cookies.clear()
        token = await csrf_of(me, "/login")
        assert (await _login(me, token, "password123", "203.0.113.1")).status_code == 303  # 내 기기 기억
        assert me.cookies.get(auth.DEVICE_COOKIE)
        me.cookies.delete("session")  # 로그아웃한 것처럼: 기기 표시만 남는다
        atk = await csrf_of(attacker, "/login")
        for i in range(2):
            await _login(attacker, atk, "wrongpass1", f"198.51.100.{i}")
        blocked = await _login(attacker, atk, "password123", "198.51.100.9")
        assert blocked.status_code == 429  # 처음 보는 기기는 막힌다
        token = await csrf_of(me, "/login")
        assert (await _login(me, token, "password123", "203.0.113.1")).status_code == 303
