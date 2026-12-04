"""책에게 물어보기의 하이브리드 검색(벡터 + 낱말 겹침, app/services/retrieval.py). 가짜 AI 만 쓴다."""

from __future__ import annotations

import re

import pytest

from app.core.config import get_settings
from app.models import Book, BookChunk, LibraryEntry, Shelf, User
from app.services import ai, rag, retrieval, vectors

DIM = get_settings().ai_embed_dim

# 이름 · 숫자가 쪽마다 다르다. 마지막 쪽은 질문과 글자까지 똑같은 문장을 품고 있다
PAGES = [
    "바닷가 마을에 아침 안개가 내려앉았다. 사람들은 그물을 손질하며 날씨 이야기를 했다.",
    "등대지기 한석주는 매일 저녁 렌즈를 닦았다. 그는 마을 사람들과 말을 잘 섞지 않았다.",
    "장날이면 사람들은 읍내로 나가 생선을 팔았다. 아이들은 부두에서 게를 잡으며 놀았다.",
    "겨울이 오자 바람이 거세졌다. 마을 사람들은 문을 닫고 화롯가에 모여 앉았다.",
    "비밀결말표지 한석주는 마지막 날 밤 등대를 떠났다. 한석주가 남긴 편지에는 서른일곱 척의 배 이름이 적혀 있었다.",
]


def unit(i: int) -> list[float]:
    v = [0.0] * DIM
    v[i] = 1.0
    return v


@pytest.fixture
def fake_ai(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "ai_provider", "fake")
    monkeypatch.setattr(s, "feature_ai_rag", True)
    monkeypatch.setattr(s, "ai_daily_requests", 40)
    monkeypatch.setattr(s, "ai_hybrid_search", True)
    return s


@pytest.fixture
def blind_vectors(monkeypatch):
    """벡터가 아무것도 못 찾게 한다 — 질문(물음표로 끝남)과 조각이 늘 직각(유사도 0)이다."""

    async def embed(texts, *, http=None):
        return [unit(0) if t.rstrip().endswith("?") else unit(1) for t in texts]

    monkeypatch.setattr(ai, "embed", embed)


@pytest.fixture
def captured(monkeypatch):
    """ai.chat 에 보낸 프롬프트를 모은다. 받은 첫 쪽을 근거로 답한다."""
    sent: list[str] = []

    async def chat(messages, *, system=None, max_tokens=700, json_mode=False, http=None):
        sent.append(messages[-1]["content"])
        pages = re.findall(r"\[(\d+)쪽\]", messages[-1]["content"])
        return ai.ChatResult(f"그 내용은 여기 있어요 ({pages[0]}쪽).", "fake")

    monkeypatch.setattr(ai, "chat", chat)
    return sent


async def setup(s, verified: int, texts: list[str] = PAGES) -> tuple[User, Book]:
    """책 한 권 · 독자 한 명(verified 쪽까지 읽음). 다른 사람이 끝까지 읽어 모든 쪽의 조각 벡터가 이미 있다."""
    user = User(email="reader@example.com", nickname="독자", password_hash="x")
    book = Book(
        source="wikisource",
        external_id="hybrid-test",
        title="등대",
        author="평가용",
        has_fulltext=True,
        total_chunks=len(texts),
    )
    s.add_all([user, book])
    await s.flush()
    for i, t in enumerate(texts):
        s.add(BookChunk(book_id=book.id, chunk_index=i, text=t, char_count=len(t)))
    s.add(LibraryEntry(user_id=user.id, book_id=book.id, shelf=Shelf.READING, verified_chunk=verified))
    await s.commit()
    await vectors.ensure_chunks(s, book, upto=len(texts) - 1)
    return user, book


def _pages(prompt: str) -> set[int]:
    return {int(n) for n in re.findall(r"\[(\d+)쪽\]", prompt)}


# --- 낱말 점수 -----------------------------------------------------------------------------


def test_query_grams_stay_inside_words_and_skip_question_words():
    grams = retrieval.query_grams("등대지기 한석주는 누구야? 왜")
    assert {"한석", "석주", "한석주", "등대지", "대지기"} <= set(grams)
    assert not any(" " in g for g in grams)  # 띄어쓰기를 넘는 n-gram 은 없다
    assert not any(g.startswith("누구") or g in ("구야", "왜") for g in grams)  # 물음말은 근거가 아니다
    assert retrieval.query_grams("왜? 몇") == []
    assert len(retrieval.query_grams("가나다라마바사아자차카타파하" * 30)) <= retrieval.MAX_GRAMS


def test_lexical_ranks_exact_name_first():
    texts = PAGES[:4]
    # 질문은 '한석주는', 조각은 '한석주는' · 다른 조각은 '사람들' · '마을' 같은 흔한 낱말만 겹친다
    scores = retrieval.lexical("마을 사람들이 본 한석주는 어떤 사람이야?", texts)
    best = max(range(len(texts)), key=lambda i: scores[i].score)
    assert best == 1  # 한석주가 나오는 쪽
    assert scores[1].overlap >= retrieval.LEX_FLOOR
    assert all(scores[i].overlap < retrieval.LEX_FLOOR for i in (0, 2, 3))
    # 조사가 달라도('한석주가') 이름에서 겹친다
    assert retrieval.lexical("한석주가 닦은 건 뭐야?", texts)[1].overlap >= retrieval.LEX_FLOOR


def test_lexical_is_zero_without_overlap():
    assert [x.score for x in retrieval.lexical("qqqq wwww", PAGES)] == [0.0] * len(PAGES)
    assert retrieval.lexical("한석주", []) == []


def test_fuse_without_lexical_overlap_is_vector_only():
    pool = [vectors.Piece(i, 0, s, PAGES[i]) for i, s in enumerate([0.9, 0.5, 0.3, 0.05, -0.1])]
    got = retrieval.fuse(pool, "qqqq wwww", k=2, floor=0.2)
    assert got == pool[:2]
    assert retrieval.fuse(pool, "qqqq wwww", k=6, floor=0.2) == pool[:3]
    assert retrieval.fuse(pool, "qqqq wwww", k=6, floor=0.95) == []


def test_fuse_adds_an_exact_name_piece_the_vectors_missed():
    # 벡터로는 1쪽(인덱스 0)만 관련 있고, 한석주가 나오는 쪽은 벡터 순위가 낮다
    pool = [vectors.Piece(i, 0, s, PAGES[i]) for i, s in enumerate([0.3, 0.01, 0.0, -0.1])]
    got = retrieval.fuse(pool, "한석주는 저녁마다 뭘 했어?", k=6, floor=0.2)
    assert [p.chunk_index for p in got] == [1, 0]  # 두 신호가 겹친 조각이 앞에


# --- 스포일러 가드 -------------------------------------------------------------------------


async def test_later_pages_never_appear_even_on_a_perfect_match(session_factory, fake_ai, captured):
    question = "비밀결말표지 한석주는 마지막 날 밤 등대를 떠났다. 한석주가 남긴 편지에는 무엇이 적혀 있었어?"
    async with session_factory() as s:
        user, book = await setup(s, verified=1)  # 2쪽까지 읽음
        query = (await ai.embed([question]))[0]
        # 벡터 기준을 없애(모든 조각이 '관련 있음') 마지막 쪽이 끼어들 틈을 최대로 줘도
        for floor in (-1.0, rag.min_score()):
            found = await retrieval.find(s, book.id, 1, question, query, k=50, floor=floor)
            assert found and all(p.chunk_index <= 1 for p in found)
            assert all("비밀결말표지" not in p.text for p in found)
        a = await rag.ask(s, user, book, question)
    assert a.kind == "ok" and a.pages and all(p <= 2 for p in a.pages)
    assert len(captured) == 1 and 2 in _pages(captured[0]) and _pages(captured[0]) <= {1, 2}
    body = captured[0].split("\n질문:", 1)[0]  # 질문 글자 자체는 독자가 쓴 것
    for later in ("비밀결말표지", "서른일곱", "[5쪽]", "떠났다"):
        assert later not in body and later not in a.text


# --- 설정 끄기 · 관련 없음 -----------------------------------------------------------------


async def test_setting_off_is_exactly_the_old_vector_search(session_factory, fake_ai, monkeypatch):
    async with session_factory() as s:
        _, book = await setup(s, verified=3)
        monkeypatch.setattr(fake_ai, "ai_hybrid_search", False)
        for q in ("한석주는 저녁마다 뭘 했어?", "장날에 사람들은 무엇을 했어?", "qqqq wwww"):
            query = (await ai.embed([q]))[0]
            # rag.ask 가 예전에 하던 그대로: 벡터 TOP_K 개 → 읽은 쪽 · 기준 유사도로 거르기
            old = await vectors.nearest_pieces(s, book.id, 3, query, rag.TOP_K)
            old = [p for p in old if p.chunk_index <= 3 and p.score >= rag.min_score()]
            assert await retrieval.find(s, book.id, 3, q, query, rag.TOP_K, rag.min_score()) == old


async def test_switch_decides_whether_an_exact_name_is_found(
    session_factory, fake_ai, blind_vectors, captured, monkeypatch
):
    async with session_factory() as s:
        user, book = await setup(s, verified=3)
        monkeypatch.setattr(fake_ai, "ai_hybrid_search", False)
        off = await rag.ask(s, user, book, "한석주는 저녁마다 뭘 했어?")
        assert off.kind == "not_found" and captured == []  # 벡터만으로는 못 찾는다
        monkeypatch.setattr(fake_ai, "ai_hybrid_search", True)
        on = await rag.ask(s, user, book, "한석주는 저녁마다 뭘 했어?")
    assert on.kind == "ok" and on.pages == [2]
    assert _pages(captured[0]) == {2}  # 흔한 낱말만 겹친 쪽은 보내지 않는다


@pytest.mark.parametrize("question", ["그 사람은 왜 울었어?", "이 책의 결말은 어떻게 돼?", "qqqq wwww zzzz?"])
async def test_unrelated_question_is_not_found_without_calling_chat(
    session_factory, fake_ai, blind_vectors, captured, question
):
    async with session_factory() as s:
        user, book = await setup(s, verified=3)
        a = await rag.ask(s, user, book, question)
    assert a.kind == "not_found" and a.text == rag.NOT_FOUND
    assert captured == []
