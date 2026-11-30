"""탐색의 '이어 읽기' 큰 카드 — 앱에서 펼칠 수 있는 책(쪽이 있는 책)을 먼저, 서점 책은 '0쪽'으로 보이지 않게."""

from app.models import Book, Shelf
from tests.conftest import signup
from tests.test_api import upstream
from tests.test_posts import add_book, done, uid


async def test_continue_card_prefers_a_readable_book_and_never_shows_zero_pages(api, session_factory):
    c = api(upstream)
    async with done(c):
        await signup(c, "harin@example.com", "하린")
        me = await uid(session_factory, "harin@example.com")
        await add_book(session_factory, "서점 책", source="store", shelf=Shelf.READING, user_id=me)
        html = (await c.get("/discover")).text
        assert "/ 0쪽" not in html and "/0쪽" not in html
        assert "책 보기" in html  # 쪽이 없는 책은 '계속 읽기' 대신

        bid = await add_book(session_factory, "봄봄", shelf=Shelf.READING, user_id=me)
        async with session_factory() as s:
            (await s.get(Book, bid)).total_chunks = 7
            await s.commit()
        html = (await c.get("/discover")).text
        now = html.split('class="now glass-card"', 1)[1].split("</a>", 1)[0]
        assert "봄봄" in now and "1 / 7쪽" in now and "계속 읽기" in now
