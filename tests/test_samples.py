"""샘플 계정 · 둘러보기(/look) · 동그라미 넘겨 보기(/stories/{id}). (첫 화면 책 띠는 test_showcase.py)

- 샘플 계정은 이메일 도메인(@sample.haedok.app)으로 가른다 — 가입할 수 없고, 친구 신청도 받지 않는다.
- 로그인하지 않은 사람은 샘플 계정의 공개 게시물 · 사진 · 프로필 사진만 본다. 진짜 사용자의 글은 '가입한 모두'
  공개여도 둘러보기에 나오지 않는다.
- 동그라미 줄은 친구가 적으면 샘플 계정으로 채우고, 누르면 최근 게시물을 JSON 으로 받는다.
"""

import pytest

from app.core.config import get_settings
from app.models import User
from app.models_posts import PostPhoto, ReadingPost
from app.services import feed as feed_svc
from app.services import post_photos
from app.services import sample as sample_svc
from tests.conftest import SENT_CODES, csrf_of, signup
from tests.test_api import upstream
from tests.test_posts import done, uid


@pytest.fixture(autouse=True)
def flags(monkeypatch):
    s = get_settings()
    for name in ("feature_posts", "feature_chat"):
        monkeypatch.setattr(s, name, True)


def _jpeg() -> bytes:
    from tests.test_post_photos import TINY  # 진짜 16×12 JPEG

    return TINY


async def _sample(session_factory, slug="sora", nick="소라", *, avatar=True) -> int:
    async with session_factory() as s:
        u = User(
            nickname=nick,
            email=sample_svc.email_for(slug),
            password_hash=None,
            avatar=_jpeg() if avatar else None,
        )
        s.add(u)
        await s.commit()
        return u.id


async def _post(session_factory, author_id: int, title: str, *, visibility="all", photo=False) -> int:
    async with session_factory() as s:
        p = ReadingPost(
            author_id=author_id,
            book_source="store",
            external_id=title,
            book_title=title,
            status="done",
            rating=4,
            caption="좋았어요 ||결말은 비밀||",
            visibility=visibility,
            post_day="2026-11-28",
        )
        s.add(p)
        await s.flush()
        if photo:
            clean = post_photos.check_upload(_jpeg())
            s.add(
                PostPhoto(
                    post_id=p.id,
                    idx=0,
                    data=clean.data,
                    width=clean.width,
                    height=clean.height,
                    digest=clean.digest,
                )
            )
        await s.commit()
        return p.id


def test_sample_email_rule():
    assert sample_svc.is_sample_email("Sora@Sample.Haedok.App")
    assert not sample_svc.is_sample_email("sora@haedok.app")
    assert not sample_svc.is_sample_email(None)
    assert User(email=sample_svc.email_for("x")).is_sample
    assert not User(email="x@example.com").is_sample


async def test_nobody_can_sign_up_with_the_sample_domain(api):
    c = api(upstream)
    async with done(c):
        token = await csrf_of(c)
        r = await c.post(
            "/signup",
            data={
                "nickname": "가짜",
                "email": sample_svc.email_for("me"),
                "password": "password123",
                "password_confirm": "password123", "agree": "on", "age14": "on",
                "csrf": token,
            },
        )
        assert r.status_code == 200 and "이 주소로는 가입할 수 없어요" in r.text  # 폼을 다시 그린다
        assert sample_svc.email_for("me") not in SENT_CODES


async def test_look_shows_only_sample_posts_to_guests(api, session_factory):
    real = api(upstream)
    async with done(real):
        await signup(real, "harin@example.com", "하린")
        me = await uid(session_factory, "harin@example.com")
        mine = await _post(session_factory, me, "진짜 사람의 공개 글")
        sid = await _sample(session_factory)
        shown = await _post(session_factory, sid, "샘플 공개 글", photo=True)
        hidden = await _post(session_factory, sid, "샘플 친구만 글", visibility="friends")

        guest = api(upstream)
        r = await guest.get("/look")
        assert r.status_code == 200
        html = r.text
        assert "샘플 공개 글" in html and f'id="look-{shown}"' in html
        assert "진짜 사람의 공개 글" not in html and f'id="look-{mine}"' not in html
        assert f'id="look-{hidden}"' not in html
        assert 'class="ps-sample"' in html  # 이름 옆 '샘플'
        assert "결말은 비밀" in html and "ps-veil" in html  # 스포일러는 가린 채로
        assert 'name="robots" content="noindex' in html
        assert f'data-story="{sid}"' in html  # 동그라미 줄

        # 사진: 샘플 공개 글만 로그인 없이, 진짜 사람 글은 로그인으로
        assert (await guest.get(f"/media/p/{shown}/0.jpg")).status_code == 200
        r = await guest.get(f"/media/p/{mine}/0.jpg")
        assert r.status_code in (302, 303) and "/login" in r.headers["location"]
        # 프로필 사진: 샘플은 누구나, 진짜 사람은 로그인으로
        assert (await guest.get(f"/avatars/{sid}")).status_code == 200
        assert (await guest.get(f"/avatars/{me}")).status_code in (302, 303)


async def test_signed_in_strangers_see_sample_avatars_and_badges(api, session_factory):
    c = api(upstream)
    async with done(c):
        await signup(c, "harin@example.com", "하린")
        sid = await _sample(session_factory)
        pid = await _post(session_factory, sid, "샘플 공개 글")
        assert (await c.get(f"/avatars/{sid}")).status_code == 200
        html = (await c.get(f"/p/{pid}")).text
        assert 'class="ps-sample"' in html
        prof = (await c.get(f"/u/{sid}")).text
        assert "샘플 계정이에요" in prof
        assert f'action="/friends/{sid}/request"' not in prof  # 친구 신청 단추 없음


async def test_friend_request_to_a_sample_is_refused(api, session_factory):
    from sqlalchemy import func, select

    from app.models_chat import Friendship
    from tests.test_posts import token

    c = api(upstream)
    async with done(c):
        await signup(c, "harin@example.com", "하린")
        sid = await _sample(session_factory)
        r = await c.post(f"/friends/{sid}/request", data={"csrf": await token(c)})
        assert r.status_code == 303 and "err=" in r.headers["location"]
        async with session_factory() as s:
            assert await s.scalar(select(func.count()).select_from(Friendship)) == 0


async def test_story_row_fills_with_samples_and_opens_as_json(api, session_factory):
    c = api(upstream)
    async with done(c):
        await signup(c, "harin@example.com", "하린")
        me = await uid(session_factory, "harin@example.com")
        sid = await _sample(session_factory)
        p1 = await _post(session_factory, sid, "첫 책", photo=True)
        p2 = await _post(session_factory, sid, "둘째 책")
        async with session_factory() as s:
            viewer = await s.get(User, me)
            row = await feed_svc.stories(s, viewer)
        assert [st.user.id for st in row[1:]] == [sid] and row[1].sample

        html = (await c.get("/community")).text
        assert f'data-story="{sid}"' in html and "posts-stories.js" in html

        j = (await c.get(f"/stories/{sid}")).json()
        assert j["user"] == {"id": sid, "name": "소라", "sample": True}
        assert [sl["id"] for sl in j["slides"]] == [p2, p1]  # 최신이 앞
        assert j["slides"][1]["photo"] and j["slides"][1]["img"].startswith(f"/media/p/{p1}/0.jpg")
        assert "결말은 비밀" not in j["slides"][0]["text"] and "스포일러" in j["slides"][0]["text"]


async def test_stories_json_respects_visibility(api, session_factory):
    a, x = api(upstream), api(upstream)
    async with done(a, x):
        await signup(a, "harin@example.com", "하린")
        await signup(x, "seoyeon@example.com", "서연")
        harin = await uid(session_factory, "harin@example.com")
        await _post(session_factory, harin, "친구만 글", visibility="friends")
        assert (await x.get(f"/stories/{harin}")).status_code == 404  # 모르는 사람에게 친구만 글은 없다
        assert (await a.get(f"/stories/{harin}")).status_code == 200  # 나는 내 글을 본다
        guest = api(upstream)
        assert (await guest.get(f"/stories/{harin}")).status_code == 404  # 로그인 없이는 샘플만
        sid = await _sample(session_factory)
        await _post(session_factory, sid, "샘플 글")
        assert (await guest.get(f"/stories/{sid}")).status_code == 200


async def test_admin_seeds_and_removes_samples_from_the_dashboard(api, session_factory, monkeypatch):
    """실제 서버에서는 DB 주소 없이 관리자 화면의 버튼으로 넣고 지운다(앱에 실린 사진 · 프로필 사진)."""
    from app.services import showcase, showcase_data

    monkeypatch.setattr(get_settings(), "admin_emails", "admin@example.com")
    admin, someone = api(upstream), api(upstream)
    async with done(admin, someone):
        await signup(admin, "admin@example.com", "관리자")
        await signup(someone, "harin@example.com", "하린")
        html = (await admin.get("/admin")).text
        assert "샘플 독자" in html and "지금 계정 0개" in html
        token = await csrf_of(admin, "/admin")

        r = await someone.post("/admin/samples/seed", data={"csrf": await csrf_of(someone, "/posts/new")})
        assert r.status_code == 404  # 관리자만

        r = await admin.post("/admin/samples/seed", data={"csrf": token})
        assert r.status_code == 303 and "msg=" in r.headers["location"]
        async with session_factory() as s:
            assert await showcase.status(s) == (12, len(showcase_data.POSTS))
        r = await admin.post("/admin/samples/seed", data={"csrf": token})  # 두 번 눌러도 그대로
        async with session_factory() as s:
            assert await showcase.status(s) == (12, len(showcase_data.POSTS))
        assert "지금 계정 12개" in (await admin.get("/admin")).text

        guest = api(upstream)
        look = (await guest.get("/look")).text
        assert look.count('class="ps-post"') == 12  # 한 쪽에 12개
        photo = look.split('src="/media/p/', 1)[1].split('"', 1)[0]
        assert (await guest.get("/media/p/" + photo)).status_code == 200

        r = await admin.post("/admin/samples/remove", data={"csrf": token})
        assert "err=" in r.headers["location"]  # '정말 지울게요' 체크 없이는 안 지운다
        r = await admin.post("/admin/samples/remove", data={"csrf": token, "sure": "1"})
        assert r.status_code == 303
        async with session_factory() as s:
            assert await showcase.status(s) == (0, 0)
