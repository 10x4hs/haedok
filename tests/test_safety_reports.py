"""신고 대상 넓히기 — 한 줄 반응 · 대결방 공유 문장 · 사용자(프로필).

볼 수 있는 것만 신고할 수 있고(남의 방 · 아직 봉인된 쪽은 404), 내 것은 신고할 수 없고,
같은 것을 두 번 신고해도 한 줄만 남는다. 관리자는 /admin/reports 에서 보고 지우거나 처리한다.
"""

import re
from urllib.parse import unquote

from sqlalchemy import select

from app.core.config import get_settings
from app.models import RaceQuote, Reaction, Report, User
from tests.conftest import read_chunk, signup
from tests.test_api import upstream
from tests.test_race_presence import _race_pair


def meta_csrf(html: str) -> str:
    return re.search(r'<meta name="csrf" content="([^"]+)"', html).group(1)


async def _uid(session_factory, email: str) -> int:
    async with session_factory() as s:
        return await s.scalar(select(User.id).where(User.email == email))


async def _reports(session_factory) -> list[tuple]:
    async with session_factory() as s:
        rows = (await s.scalars(select(Report).order_by(Report.id))).all()
        return [(r.kind, r.target_id, r.target_user_id, r.reason, r.excerpt, r.resolved) for r in rows]


async def _react(c, book_id, token, chunk, text):
    r = await c.post(
        f"/api/v1/books/{book_id}/reactions",
        json={"chunk_index": chunk, "anchor": 0, "comment": text},
        headers={"X-CSRF-Token": token},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _quote(c, room_id, token, chunk, text):
    r = await c.post(
        f"/api/v1/races/{room_id}/quotes", json={"chunk_index": chunk, "text": text}, headers={"X-CSRF-Token": token}
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------------------------------------------------------------- 한 줄 반응


async def test_reaction_report_once_by_someone_who_can_see_it(api, clock, session_factory):
    async with api(upstream) as host, api(upstream) as friend:
        room_id, book_id, ht, ft = await _race_pair(host, friend)
        for i in range(2):
            await read_chunk(host, book_id, i, ht, clock)
        await read_chunk(friend, book_id, 0, ft, clock)
        rid = await _react(host, book_id, ht, 0, "나쁜 말")
        url = f"/api/v1/books/{book_id}/reactions/{rid}/report"

        r = await friend.post(url, json={"reason": "abuse"}, headers={"X-CSRF-Token": ft})
        assert r.status_code == 201
        again = await friend.post(url, json={"reason": "spam"}, headers={"X-CSRF-Token": ft})
        assert again.status_code == 201  # 두 번째는 조용히 무시

        own = await host.post(url, json={"reason": "spam"}, headers={"X-CSRF-Token": ht})
        assert own.status_code == 422 and "내 반응" in own.json()["detail"]
        bad = await friend.post(url, json={"reason": "<x>"}, headers={"X-CSRF-Token": ft})
        assert bad.status_code == 422
        no_csrf = await friend.post(url, json={"reason": "spam"})
        assert no_csrf.status_code == 403
    host_id = await _uid(session_factory, "host@example.com")
    assert await _reports(session_factory) == [("reaction", rid, host_id, "abuse", "나쁜 말", False)]


async def test_reaction_report_hidden_outside_room_and_on_sealed_pages(api, clock, session_factory):
    async with api(upstream) as host, api(upstream) as friend, api(upstream) as stranger:
        room_id, book_id, ht, ft = await _race_pair(host, friend)
        for i in range(3):
            await read_chunk(host, book_id, i, ht, clock)
        sealed = await _react(host, book_id, ht, 2, "결말 스포")  # 친구는 아직 2쪽을 못 읽었다
        open_one = await _react(host, book_id, ht, 0, "첫 쪽")
        r = await friend.post(
            f"/api/v1/books/{book_id}/reactions/{sealed}/report",
            json={"reason": "spoiler"},
            headers={"X-CSRF-Token": ft},
        )
        assert r.status_code == 404  # 봉인돼 보이지 않는 반응은 신고할 수도 없다

        await signup(stranger, email="s@example.com", nickname="남")
        st = meta_csrf((await stranger.get(f"/books/{book_id}")).text)
        for i in range(3):
            await read_chunk(stranger, book_id, i, st, clock)
        r = await stranger.post(
            f"/api/v1/books/{book_id}/reactions/{open_one}/report",
            json={"reason": "spam"},
            headers={"X-CSRF-Token": st},
        )
        assert r.status_code == 404  # 같은 방이 아니면 보이지 않는다
        missing = await friend.post(
            f"/api/v1/books/{book_id}/reactions/99999/report", json={"reason": "spam"}, headers={"X-CSRF-Token": ft}
        )
        assert missing.status_code == 404
    assert await _reports(session_factory) == []


# ---------------------------------------------------------------- 공유 문장


async def test_quote_report_rules(api, clock, session_factory):
    async with api(upstream) as host, api(upstream) as friend, api(upstream) as stranger:
        room_id, book_id, ht, ft = await _race_pair(host, friend)
        for i in range(3):
            await read_chunk(host, book_id, i, ht, clock)
        await read_chunk(friend, book_id, 0, ft, clock)
        seen = await _quote(host, room_id, ht, 0, "모두 보는 문장")
        ahead = await _quote(host, room_id, ht, 2, "뒤쪽 문장")
        h = {"X-CSRF-Token": ft}

        ok = await friend.post(f"/api/v1/races/{room_id}/quotes/{seen}/report", json={"reason": "spam"}, headers=h)
        assert ok.status_code == 201
        dup = await friend.post(f"/api/v1/races/{room_id}/quotes/{seen}/report", json={"reason": "abuse"}, headers=h)
        assert dup.status_code == 201
        sealed = await friend.post(
            f"/api/v1/races/{room_id}/quotes/{ahead}/report", json={"reason": "spoiler"}, headers=h
        )
        assert sealed.status_code == 404
        own = await host.post(
            f"/api/v1/races/{room_id}/quotes/{seen}/report", json={"reason": "spam"}, headers={"X-CSRF-Token": ht}
        )
        assert own.status_code == 422

        await signup(stranger, email="s@example.com", nickname="남")
        st = meta_csrf((await stranger.get("/")).text)
        outsider = await stranger.post(
            f"/api/v1/races/{room_id}/quotes/{seen}/report", json={"reason": "spam"}, headers={"X-CSRF-Token": st}
        )
        assert outsider.status_code == 404
        # 다른 방 번호로 이 방의 문장을 가리켜도 안 된다
        wrong_room = await friend.post(
            f"/api/v1/races/{room_id + 1}/quotes/{seen}/report", json={"reason": "spam"}, headers=h
        )
        assert wrong_room.status_code == 404
    host_id = await _uid(session_factory, "host@example.com")
    assert await _reports(session_factory) == [("quote", seen, host_id, "spam", "모두 보는 문장", False)]


# ---------------------------------------------------------------- 사용자(프로필)


async def test_user_report_from_profile(api, session_factory):
    async with api(upstream) as a, api(upstream) as b:
        await signup(a, email="a@example.com", nickname="가람")
        await signup(b, email="b@example.com", nickname="나래")
        ia, ib = await _uid(session_factory, "a@example.com"), await _uid(session_factory, "b@example.com")
        page = await a.get(f"/u/{ib}")
        assert f'action="/u/{ib}/report"' in page.text  # 남의 프로필에는 신고 칸이 있다
        assert f'action="/u/{ia}/report"' not in (await a.get(f"/u/{ia}")).text

        token = meta_csrf(page.text)
        r = await a.post(f"/u/{ib}/report", data={"csrf": token, "reason": "abuse"})
        assert r.status_code == 303 and "신고를 받았어요" in unquote(r.headers["location"])
        await a.post(f"/u/{ib}/report", data={"csrf": token, "reason": "spam"})  # 두 번째는 무시
        me = await a.post(f"/u/{ia}/report", data={"csrf": token, "reason": "spam"})
        assert "나를 신고할 수는 없어요" in unquote(me.headers["location"])
        bad = await a.post(f"/u/{ib}/report", data={"csrf": token, "reason": "nope"})
        assert "이유를 골라" in unquote(bad.headers["location"])
        assert (await a.post("/u/99999/report", data={"csrf": token, "reason": "spam"})).status_code == 404
        assert (await a.post(f"/u/{ib}/report", data={"reason": "spam"})).status_code == 403  # CSRF

        # 차단한 사이면 프로필처럼 신고도 없는 사람 취급
        bt = meta_csrf((await b.get("/")).text)
        await b.post(f"/friends/{ia}/block", data={"csrf": bt})
        blocked = await b.post(f"/u/{ia}/report", data={"csrf": bt, "reason": "spam"})
        assert blocked.status_code == 404
    assert await _reports(session_factory) == [("user", ib, ib, "abuse", "나래", False)]


# ---------------------------------------------------------------- 관리자 화면


async def test_admin_sees_and_handles_new_reports(api, clock, session_factory, monkeypatch):
    monkeypatch.setattr(get_settings(), "admin_emails", "host@example.com")
    async with api(upstream) as host, api(upstream) as friend:
        room_id, book_id, ht, ft = await _race_pair(host, friend)
        for i in range(2):
            await read_chunk(friend, book_id, i, ft, clock)
        await read_chunk(host, book_id, 0, ht, clock)
        rid = await _react(friend, book_id, ft, 0, "광고 반응")
        qid = await _quote(friend, room_id, ft, 0, "광고 문장")
        fid = await _uid(session_factory, "friend@example.com")
        h = {"X-CSRF-Token": ht}
        await host.post(f"/api/v1/books/{book_id}/reactions/{rid}/report", json={"reason": "spam"}, headers=h)
        await host.post(f"/api/v1/races/{room_id}/quotes/{qid}/report", json={"reason": "abuse"}, headers=h)
        await host.post(f"/u/{fid}/report", data={"csrf": ht, "reason": "spam"})

        assert (await friend.get("/admin/reports")).status_code == 404  # 관리자가 아니면 없는 화면
        html = (await host.get("/admin/reports")).text
        assert "광고 반응" in html and "광고 문장" in html and "한 줄 반응" in html and "공유 문장" in html
        assert f'href="/u/{fid}"' in html  # 신고당한 사람의 프로필로 간다
        assert "광고·도배 1" in html

        token = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
        r = await host.post(f"/admin/reports/reaction/{rid}/delete", data={"csrf": token})
        assert r.status_code == 303
        r = await host.post(f"/admin/reports/quote/{qid}/delete", data={"csrf": token})
        assert r.status_code == 303
        r = await host.post(f"/admin/reports/user/{fid}/resolve", data={"csrf": token})
        assert r.status_code == 303
        assert (await host.post(f"/admin/reports/user/{fid}/delete", data={"csrf": token})).status_code == 404
        assert (await friend.post(f"/admin/reports/quote/{qid}/delete", data={"csrf": ft})).status_code == 404

        async with session_factory() as s:
            assert await s.get(Reaction, rid) is None and await s.get(RaceQuote, qid) is None
        feed = (await friend.get(f"/api/v1/races/{room_id}/quotes")).json()["items"]
        assert feed == []
        after = (await host.get("/admin/reports")).text
        assert "광고 반응" in after and "지워짐" in after  # 지운 뒤에도 무엇을 지웠는지 남는다
    assert [row[-1] for row in await _reports(session_factory)] == [True, True, True]
