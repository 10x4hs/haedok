"""계정 삭제가 흔적을 남기지 않는지 — 메일 기록 · 속도 제한 키 · 재설정 · 가입 대기, 그리고 대결방 넘기기.

내 정보에서 지우든 관리자가 지우든 같은 함수(auth.delete_account)를 거친다.
"""

import datetime as dt

import pytest
from sqlalchemy import func, insert, select, text

from app.core import ratelimit
from app.core.config import get_settings
from app.models import (
    Battle,
    BattleType,
    Book,
    MailLog,
    PasswordReset,
    Room,
    RoomMember,
    SignupVerification,
    Team,
    User,
)
from app.models_chat import ChatMessage, ChatThread
from tests.conftest import csrf_of, signup
from tests.test_api import upstream

LEAVER = "leaver@example.com"
STAY = "stay@example.com"


async def fk_on(session_factory) -> None:
    """운영(Postgres)처럼 FK CASCADE를 켠다 — StaticPool이라 이 연결 하나를 모두가 쓴다."""
    async with session_factory() as s:
        await s.execute(text("PRAGMA foreign_keys=ON"))


async def seed_traces(session_factory, email: str) -> None:
    """이메일이 남는 행을 하나씩 만든다 — 메일 기록, 재설정·가입 대기, 이메일이 들어간 제한 키."""
    async with session_factory() as s:
        s.add(MailLog(to_email=email, kind="signup_code", ok=True, transport="log"))
        s.add(PasswordReset(email=email, code_hash="0" * 64, expires_at=0, sent_at=0))
        s.add(
            SignupVerification(
                email=email, nickname="대기", password_hash="x", code_hash="0" * 64, expires_at=0, sent_at=0
            )
        )
        await s.commit()
        await ratelimit.check_login(s, email, "203.0.113.7")
        await ratelimit.check_signup(s, email, "203.0.113.7")
        await ratelimit.check(s, f"reset:{email}", 5, 600, "")


async def traces(session_factory, email: str) -> dict[str, int]:
    async with session_factory() as s:
        keys = (await s.scalars(select(ratelimit.rate_limits.c.key))).all()
        return {
            "mail": await s.scalar(select(func.count()).where(MailLog.to_email == email)),
            "reset": await s.scalar(select(func.count()).where(PasswordReset.email == email)),
            "pending": await s.scalar(select(func.count()).where(SignupVerification.email == email)),
            "keys": sum(email in k for k in keys),
        }


async def user_id(session_factory, email: str) -> int:
    async with session_factory() as s:
        return await s.scalar(select(User.id).where(User.email == email))


async def add_user(session_factory, email: str, nickname: str) -> int:
    async with session_factory() as s:
        u = User(nickname=nickname, email=email, password_hash="x")
        s.add(u)
        await s.commit()
        return u.id


async def make_room(session_factory, owner: int, members: list[tuple[int, int]]) -> int:
    """owner의 방. members는 (user_id, 방장보다 몇 분 늦게 들어왔는지)."""
    t0 = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
    async with session_factory() as s:
        book = Book(source="wikisource", external_id="긴 책", title="긴 책", total_chunks=20, has_fulltext=True)
        s.add(book)
        await s.flush()
        room = Room(book_id=book.id, owner_id=owner, name="긴 책", invite_code=f"R{owner:05d}")
        s.add(room)
        await s.flush()
        s.add(RoomMember(room_id=room.id, user_id=owner, joined_at=t0))
        for uid, minutes in members:
            s.add(RoomMember(room_id=room.id, user_id=uid, joined_at=t0 + dt.timedelta(minutes=minutes)))
        await s.commit()
        return room.id


async def room_chat(session_factory, room_id: int, author: int, body: str) -> None:
    async with session_factory() as s:
        thread = ChatThread(room_id=room_id)
        s.add(thread)
        await s.flush()
        s.add(ChatMessage(thread_id=thread.id, user_id=author, body=body))
        await s.commit()


async def delete_me(c) -> str:
    token = await csrf_of(c, "/me")
    r = await c.post("/me/delete", data={"confirm_email": LEAVER, "csrf": token})
    assert r.status_code == 303
    return r.headers["location"]


async def test_delete_account_leaves_no_email_traces(api, session_factory):
    async with api(upstream) as c, api(upstream) as other:
        await signup(c, email=LEAVER)
        await signup(other, email=STAY, nickname="남는 사람")
        await seed_traces(session_factory, LEAVER)
        await seed_traces(session_factory, STAY)
        await fk_on(session_factory)
        assert all((await traces(session_factory, LEAVER)).values())
        assert not (await delete_me(c)).startswith("/me")
    assert await traces(session_factory, LEAVER) == {"mail": 0, "reset": 0, "pending": 0, "keys": 0}
    assert all((await traces(session_factory, STAY)).values())  # 다른 사람 것은 그대로


async def test_owned_room_passes_to_earliest_member_and_keeps_chat(api, session_factory):
    async with api(upstream) as c:
        await signup(c, email=LEAVER)
        leaver = await user_id(session_factory, LEAVER)
        late = await add_user(session_factory, "late@example.com", "늦게")
        early = await add_user(session_factory, "early@example.com", "일찍")
        room_id = await make_room(session_factory, leaver, [(late, 30), (early, 5)])
        await room_chat(session_factory, room_id, early, "다른 멤버의 이야기")
        await fk_on(session_factory)
        await delete_me(c)
    async with session_factory() as s:
        room = await s.get(Room, room_id)
        assert room is not None and room.owner_id == early
        members = (await s.scalars(select(RoomMember.user_id).where(RoomMember.room_id == room_id))).all()
        assert sorted(members) == sorted([early, late])
        assert (await s.scalars(select(ChatMessage.body))).all() == ["다른 멤버의 이야기"]


async def test_owned_room_alone_is_deleted(api, session_factory):
    async with api(upstream) as c:
        await signup(c, email=LEAVER)
        room_id = await make_room(session_factory, await user_id(session_factory, LEAVER), [])
        await fk_on(session_factory)
        await delete_me(c)
    async with session_factory() as s:
        assert await s.get(Room, room_id) is None


@pytest.fixture
def admin_emails(monkeypatch):
    monkeypatch.setattr(get_settings(), "admin_emails", "admin@example.com")


async def test_admin_delete_uses_the_same_cleanup(api, admin_emails, session_factory):
    async with api(upstream) as victim, api(upstream) as admin:
        await signup(victim, email=LEAVER)
        await signup(admin, email="admin@example.com", nickname="관리자")
        leaver = await user_id(session_factory, LEAVER)
        friend = await add_user(session_factory, "friend@example.com", "친구")
        room_id = await make_room(session_factory, leaver, [(friend, 1)])
        await seed_traces(session_factory, LEAVER)
        await fk_on(session_factory)
        token = await csrf_of(admin, "/me")
        r = await admin.post(f"/admin/users/{leaver}/delete", data={"csrf": token, "confirm": "1"})
        assert r.status_code == 303 and "msg=" in r.headers["location"]
    assert await traces(session_factory, LEAVER) == {"mail": 0, "reset": 0, "pending": 0, "keys": 0}
    async with session_factory() as s:
        assert (await s.get(Room, room_id)).owner_id == friend


async def test_user_delete_that_hits_a_constraint_shows_an_error(api, session_factory):
    """지우다 FK에 걸리면(팀이 대결에 쓰이는 등) 500 대신 안내 문구를 띄우고 계정을 그대로 둔다."""
    async with api(upstream) as c:
        await signup(c, email=LEAVER)
        leaver = await user_id(session_factory, LEAVER)
        async with session_factory() as s:
            book = Book(source="wikisource", external_id="팀 책", title="팀 책")
            mine, theirs = Team(name="우리", created_by=leaver), Team(name="그들", created_by=leaver)
            s.add_all([book, mine, theirs])
            await s.flush()
            now = dt.datetime.now(dt.UTC)
            s.add(
                Battle(
                    type=BattleType.PAGE_RACE,
                    book_id=book.id,
                    team_a_id=mine.id,
                    team_b_id=theirs.id,
                    starts_at=now,
                    ends_at=now,
                )
            )
            await s.commit()
        await fk_on(session_factory)
        location = await delete_me(c)
        assert "account_error=delete" in location
        page = (await c.get(location.split("#")[0])).text  # 로그인은 그대로
        assert "계정을 지우지 못했어요" in page
    async with session_factory() as s:
        assert await s.get(User, leaver) is not None


async def test_rate_limit_keys_of_lookalike_emails_survive(api, session_factory):
    """LIKE 와일드카드(_ %)가 든 이메일을 지워도 비슷한 남의 키까지 지우지 않는다."""
    async with api(upstream) as c:
        await signup(c, email="a_b@example.com")
        async with session_factory() as s:
            now = dt.datetime.now(dt.UTC)
            await s.execute(
                insert(ratelimit.rate_limits).values(key="login:axb@example.com|1.1.1.1", window_start=now, count=1)
            )
            await s.commit()
        token = await csrf_of(c, "/me")
        r = await c.post("/me/delete", data={"confirm_email": "a_b@example.com", "csrf": token})
        assert r.status_code == 303
    async with session_factory() as s:
        keys = (await s.scalars(select(ratelimit.rate_limits.c.key))).all()
    assert "login:axb@example.com|1.1.1.1" in keys
    assert not any("a_b@example.com" in k for k in keys)
