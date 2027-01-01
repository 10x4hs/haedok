"""대결방 멤버 관리 — 방장은 멤버를 내보내고(다시 못 들어온다), 방장이 아닌 멤버는 스스로 나간다.

내보내거나 나가도 그 사람이 남긴 문장 · 채팅은 그대로 둔다(채팅 방과 같은 규칙).
방장은 나갈 수 없다(모집 게시판과 같은 규칙) — 방을 넘기거나 지우는 기능이 없어서, 혼자 남은 방이 생기지 않게.
"""

import re
from urllib.parse import unquote

from sqlalchemy import select

from app.models import RaceQuote, RoomBan, RoomMember, User
from app.models_board import RecruitPost
from tests.conftest import read_chunk, signup
from tests.test_api import upstream
from tests.test_board import board_on, make_post, post_id_of  # noqa: F401  (fixture)
from tests.test_race_presence import _race_pair


def form_csrf(html: str) -> str:
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


async def _uid(session_factory, email: str) -> int:
    async with session_factory() as s:
        return await s.scalar(select(User.id).where(User.email == email))


async def _members(session_factory, room_id: int) -> set[int]:
    async with session_factory() as s:
        return set(await s.scalars(select(RoomMember.user_id).where(RoomMember.room_id == room_id)))


async def test_owner_removes_member_who_cannot_come_back(api, clock, session_factory):
    async with api(upstream) as host, api(upstream) as friend:
        room_id, book_id, ht, ft = await _race_pair(host, friend)
        await read_chunk(friend, book_id, 0, ft, clock)
        await read_chunk(host, book_id, 0, ht, clock)
        q = await friend.post(
            f"/api/v1/races/{room_id}/quotes", json={"chunk_index": 0, "text": "남겨 둘 문장"},
            headers={"X-CSRF-Token": ft},
        )
        assert q.status_code == 201
        host_id, friend_id = await _uid(session_factory, "host@example.com"), await _uid(
            session_factory, "friend@example.com"
        )
        page = (await host.get(f"/races/{room_id}")).text
        code = re.search(r'id="code">([A-Z0-9]{6})<', page).group(1)
        assert f'action="/races/{room_id}/kick"' in page and f'value="{friend_id}"' in page
        assert f'name="user_id" value="{host_id}"' not in page  # 나 자신은 목록에 없다
        assert f'action="/races/{room_id}/leave"' not in page  # 방장에게는 나가기가 없다

        r = await host.post(f"/races/{room_id}/kick", data={"csrf": form_csrf(page), "user_id": str(friend_id)})
        assert r.status_code == 303 and "내보냈어요" in unquote(r.headers["location"])
        assert await _members(session_factory, room_id) == {host_id}
        assert (await friend.get(f"/races/{room_id}")).status_code == 404
        assert (await friend.get(f"/api/v1/races/{room_id}/quotes")).status_code == 404

        # 초대 코드로 다시 들어오지 못한다
        preview = await friend.get(f"/join/{code}")
        assert preview.status_code == 303 and "다시 들어갈 수 없어요" in unquote(preview.headers["location"])
        again = await friend.post(f"/join/{code}", data={"csrf": ft})
        assert "다시 들어갈 수 없어요" in unquote(again.headers["location"])
        assert friend_id not in await _members(session_factory, room_id)

        # 남긴 문장은 그대로
        feed = (await host.get(f"/api/v1/races/{room_id}/quotes")).json()["items"]
        assert [x["text"] for x in feed] == ["남겨 둘 문장"]
        board = (await host.get(f"/api/v1/races/{room_id}/standings")).json()["board"]
        assert [s["nickname"] for s in board] == ["호스트"]
    async with session_factory() as s:
        assert (await s.get(RoomBan, (room_id, friend_id))) is not None
        assert len(list(await s.scalars(select(RaceQuote)))) == 1


async def test_only_the_owner_removes_and_not_themselves(api, session_factory):
    async with api(upstream) as host, api(upstream) as friend, api(upstream) as stranger:
        room_id, book_id, ht, ft = await _race_pair(host, friend)
        host_id = await _uid(session_factory, "host@example.com")
        friend_id = await _uid(session_factory, "friend@example.com")

        fpage = (await friend.get(f"/races/{room_id}")).text
        assert f'action="/races/{room_id}/kick"' not in fpage  # 방장이 아니면 내보내기 버튼이 없다
        no = await friend.post(f"/races/{room_id}/kick", data={"csrf": ft, "user_id": str(host_id)})
        assert no.status_code == 403
        self_kick = await host.post(f"/races/{room_id}/kick", data={"csrf": ht, "user_id": str(host_id)})
        assert "방장은 내보낼 수 없어요" in unquote(self_kick.headers["location"])
        ghost = await host.post(f"/races/{room_id}/kick", data={"csrf": ht, "user_id": "99999"})
        assert "이 방에 없는 사람" in unquote(ghost.headers["location"])
        no_csrf = await host.post(f"/races/{room_id}/kick", data={"user_id": str(friend_id)})
        assert no_csrf.status_code == 403

        await signup(stranger, email="s@example.com", nickname="남")
        st = form_csrf((await stranger.get("/races")).text)
        outsider = await stranger.post(f"/races/{room_id}/kick", data={"csrf": st, "user_id": str(friend_id)})
        assert outsider.status_code == 404  # 남의 방은 있는지조차 알리지 않는다
    assert await _members(session_factory, room_id) == {host_id, friend_id}


async def test_member_leaves_and_may_return(api, session_factory):
    async with api(upstream) as host, api(upstream) as friend:
        room_id, book_id, ht, ft = await _race_pair(host, friend)
        host_id, friend_id = await _uid(session_factory, "host@example.com"), await _uid(
            session_factory, "friend@example.com"
        )
        fpage = (await friend.get(f"/races/{room_id}")).text
        assert f'action="/races/{room_id}/leave"' in fpage
        code = re.search(r'id="code">([A-Z0-9]{6})<', fpage).group(1)
        assert (await friend.post(f"/races/{room_id}/leave", data={})).status_code == 403  # CSRF

        r = await friend.post(f"/races/{room_id}/leave", data={"csrf": form_csrf(fpage)})
        assert r.status_code == 303 and r.headers["location"].startswith("/races?msg=")
        assert "나왔어요" in (await friend.get(r.headers["location"])).text
        assert await _members(session_factory, room_id) == {host_id}
        assert (await friend.get(f"/races/{room_id}")).status_code == 404
        assert (await friend.post(f"/races/{room_id}/leave", data={"csrf": ft})).status_code == 404

        # 스스로 나간 사람은 다시 들어올 수 있다
        preview = await friend.get(f"/join/{code}")
        back = await friend.post(f"/join/{code}", data={"csrf": form_csrf(preview.text)})
        assert back.headers["location"] == f"/races/{room_id}"
        assert await _members(session_factory, room_id) == {host_id, friend_id}

        # 방장은 나갈 수 없다
        stay = await host.post(f"/races/{room_id}/leave", data={"csrf": ht})
        assert "방장은 나갈 수 없어요" in unquote(stay.headers["location"])
    assert host_id in await _members(session_factory, room_id)


async def test_board_room_kick_frees_seat_and_blocks_board_rejoin(api, session_factory, board_on):  # noqa: F811
    async with api(upstream) as host, api(upstream) as a:
        await signup(host, email="host@example.com", nickname="호스트")
        await signup(a, email="a@example.com", nickname="가람")
        pid = await post_id_of(await make_post(host))
        t = form_csrf((await a.get(f"/together/{pid}")).text)
        joined = await a.post(f"/together/{pid}/join", data={"csrf": t})
        room_id = int(joined.headers["location"].rsplit("/", 1)[1])
        a_id = await _uid(session_factory, "a@example.com")
        async with session_factory() as s:
            assert (await s.get(RecruitPost, pid)).seats == 2

        ht = form_csrf((await host.get(f"/races/{room_id}")).text)
        await host.post(f"/races/{room_id}/kick", data={"csrf": ht, "user_id": str(a_id)})
        async with session_factory() as s:
            assert (await s.get(RecruitPost, pid)).seats == 1  # 자리를 돌려준다
        again = await a.post(f"/together/{pid}/join", data={"csrf": t})
        assert "다시 들어갈 수 없어요" in unquote(again.headers["location"])
        async with session_factory() as s:
            assert (await s.get(RecruitPost, pid)).seats == 1
    assert a_id not in await _members(session_factory, room_id)
