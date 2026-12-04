"""AI 점검에서 남았던 세 가지 — 시간 예산 · 캐시 동시 저장 · 다른 서버 인스턴스의 '보내기'."""

import httpx
import pytest

from app.core.config import get_settings
from app.models import Book, User
from app.models_ai import AIBookCache
from app.services import ai, bookstore, reader_ai, shop_ai


@pytest.fixture
def real_provider(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "openai_compat")
    monkeypatch.setenv("AI_API_KEY", "k")
    monkeypatch.setenv("AI_BASE_URL", "https://llm.example/v1")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_no_call_when_the_request_budget_is_spent(real_provider):
    calls = []
    token = ai.start_budget(0.5)  # MIN_CALL_S 보다 적게 남았다
    try:
        async with _client(lambda r: calls.append(r) or httpx.Response(200, json={})) as http:
            with pytest.raises(ai.AIUnavailable, match="시간"):
                await ai.chat([{"role": "user", "content": "안녕"}], http=http)
    finally:
        ai.end_budget(token)
    assert calls == []


async def test_retry_wait_never_outlives_the_budget(real_provider, monkeypatch):
    slept = []

    async def no_sleep(s):
        slept.append(s)

    monkeypatch.setattr(ai.asyncio, "sleep", no_sleep)
    calls = []

    def busy(req):
        calls.append(req)
        return httpx.Response(429, headers={"retry-after": "8"})

    token = ai.start_budget(6)  # 8초 기다렸다 다시 보낼 시간은 없다
    try:
        async with _client(busy) as http:
            with pytest.raises(ai.AIUnavailable, match="429"):
                await ai.chat([{"role": "user", "content": "안녕"}], http=http)
    finally:
        ai.end_budget(token)
    assert len(calls) == 1 and slept == []

    # 예산이 없으면(스크립트 · 테스트) 예전처럼 기다렸다 다시 보낸다
    calls.clear()
    async with _client(busy) as http:
        with pytest.raises(ai.AIUnavailable):
            await ai.chat([{"role": "user", "content": "안녕"}], http=http)
    assert len(calls) == get_settings().ai_retries + 1 and slept


async def test_cache_store_survives_a_concurrent_first_insert(session_factory):
    """두 기기에서 '지난 이야기'를 같이 눌렀다 — 둘 다 '아직 없음'을 읽고, 뒤에 온 쪽이 기본 키에 걸린다."""
    async with session_factory() as s:
        user = User(nickname="하린", email="harin@example.com")
        book = Book(source="wikisource", external_id="봄봄", title="봄봄")
        s.add_all([user, book])
        await s.commit()
    async with session_factory() as first, session_factory() as second:
        u2, b2 = await second.get(User, user.id), await second.get(Book, book.id)
        assert await reader_ai._cache(second, u2, b2, "recap") is None  # 둘째가 먼저 읽고
        u1, b1 = await first.get(User, user.id), await first.get(Book, book.id)
        await reader_ai._store(first, None, u1, b1, "recap", 3, "먼저 온 글")  # 첫째가 먼저 쓴다
        await reader_ai._store(second, None, u2, b2, "recap", 4, "뒤에 온 글")  # 오류 없이 고쳐 쓴다
    async with session_factory() as s:
        row = await s.get(AIBookCache, (user.id, book.id, "recap"))
        assert (row.verified_chunk, row.body) == (4, "뒤에 온 글")


async def test_send_finds_a_store_book_this_instance_never_looked_up(monkeypatch):
    """답을 만든 인스턴스의 조회 캐시에만 있던 서점 책 — '보내기'를 받은 인스턴스가 한 번 찾아본다."""
    bookstore.clear_cache()
    item_id = "123456789"
    assert bookstore.valid_id(item_id) and shop_ai.book_of("store", item_id) is None
    looked = []

    async def lookup(client, iid):
        looked.append(iid)
        item = {"id": iid, "title": "방금 추천받은 책", "author": "누군가"}
        bookstore._lookup_cache.put(iid, item, 60)
        return item

    monkeypatch.setattr(bookstore, "lookup", lookup)
    book = await shop_ai.book_of_live(None, "store", item_id)
    assert book and book["title"] == "방금 추천받은 책" and looked == [item_id]
    assert await shop_ai.book_of_live(None, "store", "not a number") is None  # 번호 모양이 아니면 찾지 않는다
    assert await shop_ai.book_of_live(None, "wikisource", "없는 책") is None
    bookstore.clear_cache()
