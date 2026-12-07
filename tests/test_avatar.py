"""프로필 사진도 게시물 사진처럼 서버가 위치·기기 정보를 걷어 내고 저장한다(app/services/post_photos.py)."""

from sqlalchemy import select

from app.models import User
from app.services import post_photos as pp
from tests.conftest import csrf_of, signup
from tests.test_api import upstream
from tests.test_post_photos import TINY, TRAILER, with_metadata

EMAIL = "face@example.com"


async def upload(c, data: bytes, name: str = "a.jpg") -> str:
    token = await csrf_of(c, "/me")
    r = await c.post(
        "/me/profile", data={"csrf": token, "nickname": "독자"}, files={"photo": (name, data, "image/jpeg")}
    )
    assert r.status_code == 303
    return r.headers["location"]


async def stored(session_factory) -> bytes | None:
    async with session_factory() as s:
        return await s.scalar(select(User.avatar).where(User.email == EMAIL))


async def test_avatar_is_stored_without_gps_exif_comments_or_trailer(api, session_factory):
    raw = with_metadata()
    assert b"Exif" in raw and b"37.5665" in raw
    async with api(upstream) as c:
        await signup(c, email=EMAIL)
        assert await upload(c, raw) == "/me?saved=1"
    data = await stored(session_factory)
    assert data == pp.strip_jpeg(raw).data
    assert b"Exif" not in data and b"xmpmeta" not in data and b"37.5665" not in data
    assert TRAILER not in data and data.endswith(b"\xff\xd9")


async def test_broken_jpeg_avatar_is_refused(api, session_factory):
    async with api(upstream) as c:
        await signup(c, email=EMAIL)
        location = await upload(c, b"\xff\xd8\xff\xe0" + b"0" * 2000)
    assert "error=" in location
    assert await stored(session_factory) is None


async def test_avatar_size_limit_stays_300_kb(api, session_factory):
    padding = b"\xff\xfe" + (60_000).to_bytes(2, "big") + b"x" * 59_998  # 걷어 낼 COM 조각 60 KB
    too_big = TINY[:2] + padding * 6 + TINY[2:]  # 원본은 300 KB를 넘는다
    async with api(upstream) as c:
        await signup(c, email=EMAIL)
        location = await upload(c, too_big)
    assert len(too_big) > 300_000 and "error=" in location
    assert await stored(session_factory) is None
