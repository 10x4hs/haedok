"""책에게 물어보기 흘려 보내기 — ai.chat_stream · rag.CiteFilter/ask_stream · POST …/ask/stream.

스포일러 규칙: 보내지 않은 쪽을 말한 문장은 흘려 보내는 도중에도 한 글자도 나가지 않고, 'ok' 면 흘려 보낸 글을
이은 것이 한 번에 받는 ask() 의 답과 같다. 네트워크는 쓰지 않는다(가짜 공급자 · httpx.MockTransport).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import random
import re
import shutil
import subprocess
import time
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.models import User
from app.models_ai import AskLog
from app.services import ai, rag
from tests.conftest import csrf_of, signup
from tests.test_ai_rag import make_book, shelve, upstream, user_id

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def fake_ai(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "ai_provider", "fake")
    monkeypatch.setattr(s, "feature_ai_rag", True)
    monkeypatch.setattr(s, "ai_daily_requests", 40)
    monkeypatch.setattr(s, "ai_stream", True)
    monkeypatch.setattr(ai, "FAKE_DELAY_S", 0)
    return s


def _model_answer(messages, system):
    """보낸 첫 쪽을 근거로 답하고, 보내지 않은 99쪽(뒤 내용)을 지어내는 모델."""
    page = re.findall(r"\[(\d+)쪽\]", messages[-1]["content"])[0]
    text = (
        f"김첨지는 비 오는 날 인력거를 끌었어요 ({page}쪽). 아내가 아파 누워 있었어요.({page}쪽)\n"
        "끝에는 아내가 숨을 거둬요 (99쪽). 그래서 마음이 무거웠어요!"
    )
    return ai.ChatResult(text, "fake")


@pytest.fixture
def model(monkeypatch, fake_ai):
    """가짜 공급자의 답을 위 모델로 — chat() 과 chat_stream() 이 같은 답을 같은 자리에서 자른다."""
    monkeypatch.setattr(ai, "_fake_chat", _model_answer)
    return _model_answer


def events_of(body: str) -> list[tuple[str, dict]]:
    out = []
    for block in body.split("\n\n"):
        if not block.strip():
            continue
        lines = dict(line.split(": ", 1) for line in block.split("\n"))
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def texts(events) -> list[str]:
    return [d["text"] for name, d in events if name == "text"]


async def ask_both(c, book_id: int, question: str):
    token = await csrf_of(c, f"/books/{book_id}/ask")
    headers = {"X-CSRF-Token": token}
    plain = await c.post(f"/api/v1/books/{book_id}/ask", json={"question": question}, headers=headers)
    streamed = await c.post(f"/api/v1/books/{book_id}/ask/stream", json={"question": question}, headers=headers)
    return plain, streamed


async def reader_with_book(c, session_factory, verified=2):
    await signup(c)
    async with session_factory() as s:
        book = await make_book(s)
        await shelve(s, await user_id(s), book, verified=verified)
    return book


# --- 공급자: chat_stream ----------------------------------------------------------------------


async def test_fake_provider_streams_the_same_answer_in_fixed_chunks(fake_ai):
    msgs = [{"role": "user", "content": "김첨지는 왜 설렁탕을 샀어요? 비가 왔어요."}]
    whole = (await ai.chat(msgs)).text

    async def pieces():
        async with contextlib.aclosing(ai.chat_stream(msgs)) as it:
            return [p async for p in it]

    first, again = await pieces(), await pieces()
    assert len(first) > 3 and first == again  # 늘 같은 자리에서 자른다
    assert "".join(first) == whole and all(len(p) <= ai.FAKE_STEP for p in first)

    got: list[str] = []
    with ai.streaming_to(got.append):  # chat() 도 속으로 흘려 받으며 조각을 넘긴다 — 답은 같다
        assert (await ai.chat(msgs)).text == whole
    assert got == first


@pytest.fixture
def real_provider(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "openai_compat")
    monkeypatch.setenv("AI_API_KEY", "k")
    monkeypatch.setenv("AI_BASE_URL", "https://llm.example/v1")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _sse_bytes(*deltas: str, done=True) -> list[bytes]:
    out = [b": keep-alive\n\n", b'data: {"choices":[{"delta":{"role":"assistant"}}]}\n\n']
    for d in deltas:
        out.append(f"data: {json.dumps({'choices': [{'delta': {'content': d}}]}, ensure_ascii=False)}\n\n".encode())
    if done:
        out.append(b"data: [DONE]\n\n")
    return out


class Chunks(httpx.AsyncByteStream):
    """응답 몸통을 조각마다 — after 조각 뒤에는 멈추거나(stall) 끊는다(error)."""

    def __init__(self, chunks, *, stall_after=None, error_after=None):
        self.chunks, self.stall_after, self.error_after = chunks, stall_after, error_after

    async def __aiter__(self):
        for i, c in enumerate(self.chunks):
            yield c
            if i + 1 == self.stall_after:
                await asyncio.sleep(3600)
            if i + 1 == self.error_after:
                raise httpx.ReadError("연결이 끊겼어요")


def _stream_response(stream) -> httpx.Response:
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=stream)


async def _collect(http, sink=None) -> list[str]:
    got = []
    async with contextlib.aclosing(ai.chat_stream([{"role": "user", "content": "안녕"}], http=http)) as it:
        async for p in it:
            got.append(p)
            if sink is not None:
                sink.append((time.monotonic(), p))
    return got


async def test_openai_compatible_sse_is_read_delta_by_delta(real_provider):
    seen = []

    def handler(req):
        seen.append(json.loads(req.content))
        return _stream_response(Chunks(_sse_bytes("안녕", "하세요", ". (1쪽)")))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        assert await _collect(http) == ["안녕", "하세요", ". (1쪽)"]
    assert seen[0]["stream"] is True and seen[0]["model"] == get_settings().ai_chat_model

    # stream 을 모르는 공급자가 JSON 한 덩어리로 답해도 한 조각으로 받는다
    def plain(req):
        return httpx.Response(200, json={"choices": [{"message": {"content": " 한 번에 왔어요. "}}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(plain)) as http:
        assert await _collect(http) == ["한 번에 왔어요."]

    # 답하다 오류 이벤트를 보내면 쓸 수 없다
    def broken(req):
        return _stream_response(Chunks([b'data: {"error": {"message": "overloaded"}}\n\n']))

    async with httpx.AsyncClient(transport=httpx.MockTransport(broken)) as http:
        with pytest.raises(ai.AIUnavailable):
            await _collect(http)


async def test_retry_on_429_happens_only_before_the_first_byte(real_provider, monkeypatch):
    async def no_sleep(_):
        return None

    monkeypatch.setattr(ai.asyncio, "sleep", no_sleep)
    calls = []

    def busy_then_ok(req):
        calls.append(req)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "1"})
        return _stream_response(Chunks(_sse_bytes("다시 보내서 ", "받았어요.")))

    async with httpx.AsyncClient(transport=httpx.MockTransport(busy_then_ok)) as http:
        assert "".join(await _collect(http)) == "다시 보내서 받았어요."
    assert len(calls) == 2

    # 첫 바이트가 온 뒤에 끊기면 다시 보내지 않는다(이미 내준 조각이 있다)
    calls.clear()

    def cut(req):
        calls.append(req)
        return _stream_response(Chunks(_sse_bytes("앞부분만 ", "오고"), error_after=3))

    got: list[str] = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(cut)) as http:
        with pytest.raises(ai.AIUnavailable, match="끊겼"):
            async with contextlib.aclosing(ai.chat_stream([{"role": "user", "content": "q"}], http=http)) as it:
                async for p in it:
                    got.append(p)
    assert len(calls) == 1 and got == ["앞부분만 "]  # 첫 글 조각이 온 뒤에 끊겼다


async def test_time_budget_stops_a_stalled_stream(real_provider, monkeypatch):
    monkeypatch.setattr(ai, "MIN_CALL_S", 0.05)

    def stalls(req):
        return _stream_response(Chunks(_sse_bytes("첫 조각."), stall_after=3))

    timeline: list = []
    token = ai.start_budget(0.6)
    began = time.monotonic()
    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(stalls)) as http:
            with pytest.raises(ai.AIUnavailable):
                await _collect(http, timeline)
    finally:
        ai.end_budget(token)
    took = time.monotonic() - began
    assert [p for _, p in timeline] == ["첫 조각."]  # 멈추기 전 조각은 받았다
    assert 0.4 < took < 3, took  # 예산(0.6초) 즈음에 멈춘다 — 공급자의 60분 대기를 따라가지 않는다


# --- 문장 거르기: CiteFilter == clean_cites -----------------------------------------------------

_REF_PAREN = re.compile(r"\s*\(([^()]*?\d+\s*쪽[^()]*)\)")
_REF_BARE = re.compile(r"(\d+)\s*쪽")
_REF_SENT = re.compile(r"[^.!?。\n]*(?:[.!?。]+(?:[ \t]*\([^()\n]*\))?|\n|$)")


def reference_clean_cites(text: str, allowed: set[int]) -> tuple[str, list[int]]:
    """흘려 보내기 전의 clean_cites 그대로 — 새 구현이 글자 하나까지 같은지 대 본다."""
    cited, kept = [], []
    for sent in _REF_SENT.findall(text):
        if not sent.strip():
            kept.append(sent)
            continue
        nums = [int(n) for n in _REF_BARE.findall(sent)]
        if any(n not in allowed for n in nums):
            continue
        cited.extend(nums)
        kept.append(sent)
    out = _REF_PAREN.sub(lambda m: f" ({m.group(1).strip()})", "".join(kept))
    return re.sub(r"[ \t]{2,}", " ", out).strip(), sorted(set(cited))


TOKENS = [
    "김첨지는", "비가", "와요", ".", "..", "!", "?", "。", " ", "  ", "\t", "\n", "(", ")", "(3쪽)", "(99쪽)",
    " (2쪽)", "3쪽", "99 쪽", "( 2쪽 )", "(1, 3쪽)", "(메모)", " ", "1", "쪽", "아내가 숨을 거둬요",
]


def test_filter_matches_clean_cites_for_any_split_and_never_takes_back():
    rnd = random.Random(20261204)
    allowed = {1, 2, 3}
    for _ in range(4000):
        text = "".join(rnd.choice(TOKENS) for _ in range(rnd.randint(0, 24)))
        want = reference_clean_cites(text, allowed)
        assert rag.clean_cites(text, allowed) == want, text
        f, out, i = rag.CiteFilter(allowed), "", 0
        while i < len(text):
            j = i + rnd.randint(1, 6)
            out += f.feed(text[i:j])
            assert want[0].startswith(out), (text, out)  # 내보낸 글은 고치거나 거둬들이지 않는다
            i = j
        out += f.finish()
        assert (out, sorted(set(f.cited))) == want, text


def test_a_sentence_citing_an_unsent_page_is_never_emitted_even_partially():
    text = _model_answer([{"content": "[2쪽] 본문"}], None).text
    final, pages = rag.clean_cites(text, {2})
    assert "99" not in final and "숨을 거둬요" not in final and pages == [2]
    f, shown = rag.CiteFilter({2}), []
    for ch in text:  # 한 글자씩 — 모델이 가장 잘게 보내도
        if out := f.feed(ch):
            shown.append(out)
    shown.append(f.finish())
    assert "".join(shown) == final
    assert not any("99" in s or "숨" in s or "거둬" in s for s in shown)
    # 끝난 문장 단위로만 나온다: 둘째 문장의 근거 (2쪽) 이 오기 전에는 첫 문장도 꼬리를 남긴다
    assert shown[0].startswith("김첨지는") and shown[0].rstrip().endswith((".", ")"))


def test_not_found_phrase_stops_the_stream_before_it_shows():
    f = rag.CiteFilter({1}, hold_on=rag.NOT_FOUND.rstrip("."))
    assert f.feed("아직 읽은 부분에는 그 내용이 없어요. ") == ""
    assert f.feed("하지만 뒤에서는 (1쪽) 이래요.") == "" and f.finish() == ""


# --- POST /api/v1/books/{id}/ask/stream ------------------------------------------------------


@pytest.mark.parametrize("step", [1, 3, 7])
async def test_streamed_text_equals_the_non_stream_answer(api, session_factory, model, monkeypatch, step):
    monkeypatch.setattr(ai, "FAKE_STEP", step)  # '(99쪽)' 이 조각 사이에서 잘리게
    async with api(upstream) as c:
        book = await reader_with_book(c, session_factory)
        plain, streamed = await ask_both(c, book.id, "김첨지는 무엇을 했어요?")
    assert plain.status_code == streamed.status_code == 200, streamed.text
    assert streamed.headers["content-type"].startswith("text/event-stream")
    assert streamed.headers["cache-control"] == "no-store"
    events = events_of(streamed.text)
    assert events[0] == ("start", {}) and events[-1][0] == "done"
    want, done = plain.json(), events[-1][1]
    assert want["kind"] == done["kind"] == "ok"
    assert "".join(texts(events)) == done["answer"] == want["answer"]
    assert done["pages"] == want["pages"] and done["question"] == want["question"]
    assert len(texts(events)) >= 2  # 문장마다 따로 왔다
    assert not any("99" in t or "숨을" in t for t in texts(events))


async def test_answer_is_saved_once_with_the_done_id(api, session_factory, model):
    async with api(upstream) as c:
        book = await reader_with_book(c, session_factory)
        token = await csrf_of(c, f"/books/{book.id}/ask")
        r = await c.post(
            f"/api/v1/books/{book.id}/ask/stream", json={"question": "  아내는   어땠어요? "},
            headers={"X-CSRF-Token": token},
        )
        history = (await c.get(f"/api/v1/books/{book.id}/ask")).json()["items"]
    done = events_of(r.text)[-1][1]
    async with session_factory() as s:
        rows = (await s.scalars(select(AskLog))).all()
    assert len(rows) == 1 and rows[0].id == done["id"] and rows[0].answer == done["answer"]
    assert rows[0].question == "아내는 어땠어요?" and rows[0].pages == done["pages"]
    assert history[0]["id"] == done["id"]  # 끊겼을 때 화면이 찾는 기록(recover)과 같다


async def _stream(c, book_id: int, question="김첨지는 무엇을 했어요?") -> list[tuple[str, dict]]:
    token = await csrf_of(c, f"/books/{book_id}/ask")
    r = await c.post(
        f"/api/v1/books/{book_id}/ask/stream", json={"question": question}, headers={"X-CSRF-Token": token}
    )
    assert r.status_code == 200, r.text
    return events_of(r.text)


async def test_unread_capped_and_down_send_only_a_final_event(api, session_factory, model, monkeypatch):
    async with api(upstream) as c:
        await signup(c)
        async with session_factory() as s:
            book = await make_book(s)
        unread = await _stream(c, book.id)  # 아직 검증받은 쪽이 없다
        assert texts(unread) == [] and unread[-1] == ("done", rag.Answer("unread", rag.NOT_READ).as_dict()
                                                       | {"question": "김첨지는 무엇을 했어요?"})

        async with session_factory() as s:
            await shelve(s, await user_id(s), book, verified=2)
        monkeypatch.setattr(get_settings(), "ai_daily_requests", 1)
        assert events_of_kind(await _stream(c, book.id)) == "ok"
        capped = await _stream(c, book.id)
        assert texts(capped) == [] and capped[-1][1]["kind"] == "capped"
        assert capped[-1][1]["answer"] == rag.CAPPED and capped[-1][1]["id"] is None

        monkeypatch.setattr(get_settings(), "ai_daily_requests", 40)

        async def down(*a, **k):
            raise ai.AIUnavailable("AI 서버가 503 를 돌려줬어요")
            yield ""  # pragma: no cover — 비동기 생성기로 만든다

        monkeypatch.setattr(ai, "chat_stream", down)
        failed = await _stream(c, book.id)
        assert texts(failed) == [] and failed[-1][1]["kind"] == "down" and failed[-1][1]["answer"] == rag.DOWN
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(AskLog)) == 1  # 처음 'ok' 한 번만 저장


def events_of_kind(events) -> str:
    return events[-1][1]["kind"]


async def test_ai_cut_mid_answer_ends_down_and_saves_nothing(api, session_factory, model, monkeypatch):
    async def half(messages, *, system=None, max_tokens=700, http=None):
        page = re.findall(r"\[(\d+)쪽\]", messages[-1]["content"])[0]
        yield f"앞부분은 왔어요 ({page}쪽). 뒷"
        raise ai.AIUnavailable("AI 답을 받다가 끊겼어요")

    monkeypatch.setattr(ai, "chat_stream", half)
    async with api(upstream) as c:
        book = await reader_with_book(c, session_factory)
        events = await _stream(c, book.id)
    assert events[-1][1]["kind"] == "down"  # 화면은 받은 글을 버리고 이 문구를 쓴다
    assert "뒷" not in "".join(texts(events))  # 덜 끝난 문장은 나가지 않았다
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(AskLog)) == 0


async def test_model_saying_not_found_streams_no_text(api, session_factory, fake_ai, monkeypatch):
    monkeypatch.setattr(ai, "_fake_chat", lambda m, s: ai.ChatResult("아직 읽은 부분에는 그 내용이 없어요.", "fake"))
    async with api(upstream) as c:
        book = await reader_with_book(c, session_factory)
        events = await _stream(c, book.id)
    assert texts(events) == [] and events[-1][1]["kind"] == "not_found"
    assert events[-1][1]["answer"] == rag.NOT_FOUND


async def test_stream_route_checks_like_the_json_route(api, session_factory, model, monkeypatch):
    async with api(upstream) as c:
        book = await reader_with_book(c, session_factory)
        url = f"/api/v1/books/{book.id}/ask/stream"
        token = await csrf_of(c, f"/books/{book.id}/ask")
        assert (await c.post(url, json={"question": "왜요?"})).status_code == 403  # CSRF 없음
        empty = await c.post(url, json={"question": "   "}, headers={"X-CSRF-Token": token})
        assert empty.status_code == 422
        async with session_factory() as s:
            other = User(email="o@example.com", nickname="o", password_hash="x")
            s.add(other)
            await s.commit()
            mine = await make_book(s, owner_id=other.id, eid="남의 파일")
        hidden = await c.post(f"/api/v1/books/{mine.id}/ask/stream", json={"question": "q"},
                              headers={"X-CSRF-Token": token})
        assert hidden.status_code == 404  # 남이 올린 파일은 있는지조차 알리지 않는다
        monkeypatch.setattr(get_settings(), "ai_stream", False)
        assert (await c.post(url, json={"question": "왜요?"}, headers={"X-CSRF-Token": token})).status_code == 404
    async with api(upstream) as anon:
        assert (await anon.post(url, json={"question": "왜요?"})).status_code == 401
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(AskLog)) == 0


async def test_leaving_mid_stream_stops_the_question(session_factory, fake_ai, monkeypatch):
    gate = asyncio.Event()

    async def slow(messages, *, system=None, max_tokens=700, http=None):
        page = re.findall(r"\[(\d+)쪽\]", messages[-1]["content"])[0]
        yield f"첫 문장이에요 ({page}쪽). "
        yield "둘째"
        await gate.wait()  # 받는 쪽이 떠날 때까지 멈춰 있다
        yield " 문장."

    monkeypatch.setattr(ai, "chat_stream", slow)
    async with session_factory() as s:
        s.add(User(email="a@example.com", nickname="a", password_hash="x"))
        await s.commit()
        uid = await user_id(s, "a@example.com")
        book = await make_book(s)
        await shelve(s, uid, book, verified=2)
        user = await s.get(User, uid)
        it = rag.ask_stream(s, user, book, "김첨지는 무엇을 했어요?")
        name, data = await anext(it)
        assert name == "text" and data["text"].startswith("첫 문장이에요")
        await it.aclose()  # 연결이 끊겼다
        assert await s.scalar(select(func.count()).select_from(AskLog)) == 0


# --- 화면 ------------------------------------------------------------------------------------


async def test_pages_offer_the_stream_only_when_it_is_on(api, session_factory, model, monkeypatch):
    async with api(upstream) as c:
        book = await reader_with_book(c, session_factory)
        reader = (await c.get(f"/books/{book.id}")).text
        page = (await c.get(f"/books/{book.id}/ask")).text
        assert f'data-stream="/api/v1/books/{book.id}/ask/stream"' in reader
        assert reader.index("/static/ask-stream.js") < reader.index("/static/ask.js")
        assert f'data-stream="/api/v1/books/{book.id}/ask/stream"' in page and "/static/ask-page.js" in page
        assert 'id="askHistory" aria-live="polite" aria-busy="false"></ol>' in page  # 비었으면 정말 비게(:empty)
        assert 'method="post" action="/books/' in page  # 자바스크립트 없이도 폼은 그대로 보낸다
        monkeypatch.setattr(get_settings(), "ai_stream", False)
        reader = (await c.get(f"/books/{book.id}")).text
        page = (await c.get(f"/books/{book.id}/ask")).text
        assert "data-stream" not in reader and "data-stream" not in page and "ask-page.js" not in page


def test_front_end_scripts_follow_csp():
    for name in ("ask-stream.js", "ask-page.js", "ask.js"):
        src = (ROOT / "app/static" / name).read_text()
        assert "innerHTML" not in src and "eval(" not in src
    for tpl in ("ai/ask.html", "ai/_ask_sheet.html"):
        html = (ROOT / "app/templates" / tpl).read_text()
        assert not re.search(r"\son[a-z]+=", html)  # 인라인 처리기 없음


@pytest.mark.skipif(shutil.which("node") is None, reason="node 가 없으면 건너뛴다")
def test_stream_client_renders_sentence_by_sentence_in_node():
    r = subprocess.run(
        ["node", str(ROOT / "tests/js/ask_stream.test.cjs")], capture_output=True, text=True, timeout=60
    )
    assert r.returncode == 0, r.stdout + r.stderr
