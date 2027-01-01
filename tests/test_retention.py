"""보존 기간이 지난 개인정보 지우기(app/services/retention.py)와 매일 부르는 주소(/internal/cron/purge)."""

import datetime as dt
import json
from pathlib import Path

import pytest
from sqlalchemy import insert, select

from app.core import ratelimit
from app.core.config import get_settings
from app.models import MailLog, PasswordReset, SignupVerification, User
from app.models_chat import ChatMessage, ChatThread
from app.models_posts import PostComment, ReadingPost
from app.services import retention
from tests.test_api import upstream

NOW = dt.datetime(2026, 12, 7, 12, 0, tzinfo=dt.UTC)
DAY = dt.timedelta(days=1)
TS = int(NOW.timestamp())


def ago(**kw) -> dt.datetime:
    return NOW - dt.timedelta(**kw)


async def _user(s) -> int:
    u = User(nickname="독자", email="r@example.com", password_hash="x")
    s.add(u)
    await s.flush()
    return u.id


async def test_purge_drops_expired_codes_old_limits_and_old_mail_logs(session_factory):
    async with session_factory() as s:
        for email, expires in (("old@x.io", TS - 86400 - 1), ("fresh@x.io", TS - 60)):
            s.add(PasswordReset(email=email, code_hash="0", expires_at=expires, sent_at=expires - 600))
            s.add(
                SignupVerification(
                    email=email, nickname="n", password_hash="x", code_hash="0", expires_at=expires, sent_at=0
                )
            )
        s.add(MailLog(to_email="old@x.io", kind="signup_code", ok=True, transport="log", created_at=ago(days=91)))
        s.add(MailLog(to_email="new@x.io", kind="signup_code", ok=True, transport="log", created_at=ago(days=89)))
        rows = [
            ("login:old@x.io|1.1.1.1", ago(days=3)),  # 10분 창이 사흘 전에 끝났다
            ("ai-day:1", ago(days=2, minutes=1)),  # 하루 창이 하루 넘게 전에 끝났다
            ("ai-day:2", ago(hours=30)),  # 하루 창이 끝난 지 하루가 안 됐다 — 남긴다
            ("login:new@x.io|1.1.1.1", ago(minutes=5)),  # 지금 창
            # 사진 수는 1,000일짜리 창 + 날짜 키(app/services/posts.py) — 날짜로 판단한다
            ("post-photos:1:2026-12-07", ago(days=400)),
            ("post-photos:1:2026-12-06", ago(days=400)),
            ("post-photos:1:2026-12-04", ago(days=400)),
        ]
        for key, start in rows:
            await s.execute(insert(ratelimit.rate_limits).values(key=key, window_start=start, count=1))
        await s.commit()

        counts = await retention.purge(s, NOW)

        assert counts["password_resets"] == 1 and counts["signup_verifications"] == 1
        assert counts["mail_logs"] == 1 and counts["rate_limits"] == 3
        assert (await s.scalars(select(PasswordReset.email))).all() == ["fresh@x.io"]
        assert (await s.scalars(select(SignupVerification.email))).all() == ["fresh@x.io"]
        assert (await s.scalars(select(MailLog.to_email))).all() == ["new@x.io"]
        keys = set((await s.scalars(select(ratelimit.rate_limits.c.key))).all())
        assert keys == {
            "ai-day:2",
            "login:new@x.io|1.1.1.1",
            "post-photos:1:2026-12-07",
            "post-photos:1:2026-12-06",
        }


async def test_purge_blanks_text_of_long_deleted_posts_comments_and_messages(session_factory):
    async with session_factory() as s:
        uid = await _user(s)
        post_kw = dict(author_id=uid, book_source="wikisource", external_id="책", book_title="책", status="done")
        old = ReadingPost(**post_kw, caption="지운 지 오래", quote="한 줄", post_day="2026-10-01", deleted_at=ago(days=31))
        recent = ReadingPost(**post_kw, caption="지운 지 얼마 안 됨", quote="줄", post_day="2026-10-02", deleted_at=ago(days=29))
        alive = ReadingPost(**post_kw, caption="살아 있음", quote="줄", post_day="2026-10-03")
        s.add_all([old, recent, alive])
        await s.flush()
        s.add_all(
            [
                PostComment(post_id=alive.id, user_id=uid, body="옛 댓글", deleted_at=ago(days=31)),
                PostComment(post_id=alive.id, user_id=uid, body="새 댓글", deleted_at=ago(days=1)),
                PostComment(post_id=alive.id, user_id=uid, body="안 지움"),
            ]
        )
        thread = ChatThread(user_low=uid, user_high=uid + 1)
        s.add(thread)
        await s.flush()
        s.add_all(
            [
                ChatMessage(thread_id=thread.id, user_id=uid, body="옛 메시지", deleted_at=ago(days=40)),
                ChatMessage(thread_id=thread.id, user_id=uid, body="안 지움"),
            ]
        )
        await s.commit()

        counts = await retention.purge(s, NOW)
        assert counts["posts"] == 1 and counts["comments"] == 1 and counts["chat_messages"] == 1
        s.expire_all()  # 정리는 UPDATE 문으로 한다 — 세션이 들고 있는 객체를 다시 읽는다

        posts = {p.post_day: (p.caption, p.quote) for p in await s.scalars(select(ReadingPost))}
        assert posts == {
            "2026-10-01": ("", None),
            "2026-10-02": ("지운 지 얼마 안 됨", "줄"),
            "2026-10-03": ("살아 있음", "줄"),
        }
        assert sorted((await s.scalars(select(PostComment.body))).all()) == ["", "새 댓글", "안 지움"]
        assert sorted((await s.scalars(select(ChatMessage.body))).all()) == ["", "안 지움"]
        # 행은 남는다 — 답글·스레드가 어긋나지 않게
        assert len((await s.scalars(select(ChatMessage.id))).all()) == 2

        again = await retention.purge(s, NOW)  # 두 번 불러도 같은 결과(크론은 중복 호출될 수 있다)
        assert not any(again.values())


@pytest.fixture
def cron_secret(monkeypatch):
    monkeypatch.setattr(get_settings(), "cron_secret", "s3cret-value-1234")


async def test_cron_route_is_404_without_a_configured_secret(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "cron_secret", "")
    async with api(upstream) as c:
        r = await c.get("/internal/cron/purge", headers={"Authorization": "Bearer "})
    assert r.status_code == 404


async def test_cron_route_needs_the_bearer_secret(api, cron_secret):
    async with api(upstream) as c:
        assert (await c.get("/internal/cron/purge")).status_code == 401
        bad = await c.get("/internal/cron/purge", headers={"Authorization": "Bearer wrong"})
        assert bad.status_code == 401
        raw = await c.get("/internal/cron/purge", headers={"Authorization": "s3cret-value-1234"})
        assert raw.status_code == 401


async def test_cron_route_runs_the_purge(api, cron_secret, session_factory):
    async with session_factory() as s:
        s.add(PasswordReset(email="gone@x.io", code_hash="0", expires_at=0, sent_at=0))
        await s.commit()
    async with api(upstream) as c:
        r = await c.get("/internal/cron/purge", headers={"Authorization": "Bearer s3cret-value-1234"})
    assert r.status_code == 200
    assert r.json()["deleted"]["password_resets"] == 1
    assert "no-store" in r.headers["cache-control"]


def test_vercel_runs_the_purge_once_a_day():
    """Hobby 요금제는 하루 한 번까지만 된다(더 자주면 배포가 실패한다)."""
    config = json.loads((Path(__file__).parents[1] / "vercel.json").read_text())
    (cron,) = config["crons"]
    assert cron["path"] == "/internal/cron/purge"
    minute, hour, *rest = cron["schedule"].split()
    assert minute.isdigit() and hour.isdigit() and rest == ["*", "*", "*"]
