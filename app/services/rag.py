"""책에게 물어보기 — 내가 읽은 쪽까지만 근거로 답한다(스포일러 가드).

1. 검증받은 마지막 쪽(social.verified_of)을 구한다. 반응 · 방 채팅과 같은 규칙이다.
2. 그 쪽까지의 본문 조각 벡터를 (없으면) 만든다 — 한 번에 vectors.CHUNK_BUDGET 조각까지.
3. 질문을 임베딩해 이 책의 '읽은 쪽까지' 조각에서 관련 있는 TOP_K 개를 고른다(retrieval.find —
   벡터 + 낱말 겹침). 뒤쪽 조각은 SQL 에서 걸러지고, 프롬프트를 만들기 전에 한 번 더 걸러진다.
4. 가까운 조각이 없으면 AI 를 부르지 않고 "아직 읽은 부분에는 그 내용이 없어요".
5. 답에 붙은 쪽 표시 (12쪽) 는 보낸 쪽만 남긴다 — 모델이 지어낸 쪽 번호는 지운다.
최근 5개 문답을 사람 · 책마다 남긴다(ai_questions).
ask_stream 은 ask() 를 그대로 돌리며 답을 '끝난 문장' 단위로 흘려 보낸다
(CiteFilter — clean_cites 와 같은 구현).
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import re
from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass, field

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ratelimit
from app.core.config import get_settings
from app.models import Book, User
from app.models_ai import AskLog
from app.services import ai, retrieval, social, vectors

TOP_K = 6
KEEP = 5  # 사람 · 책마다 남기는 문답 수
MAX_QUESTION = 300
DAY_S = 86_400

# 시스템 프롬프트 — 바꿀 때는 여기만 보면 된다
ASK_SYSTEM = """당신은 독자가 읽고 있는 책에 대한 질문에 답하는 독서 도우미예요.
규칙:
- 사용자가 준 [N쪽] 조각만 근거로 답해요.
- 조각에 없는 내용은 짐작하지 말고 "아직 읽은 부분에는 그 내용이 없어요"라고만 답해요.
- 독자는 주어진 쪽까지만 읽었어요.
- 이 책의 뒤 내용(사건, 결말, 반전, 인물의 운명)을 알고 있더라도 절대 말하거나 암시하지 않아요.
- 근거가 된 쪽을 문장 끝에 (12쪽)처럼 붙여요. 주어진 쪽 번호만 써요.
- 쉬운 해요체로 3~5문장, 짧게 답해요. 목록이나 머리말 없이 문장으로만 써요. '~습니다'는 쓰지 않아요."""

NOT_FOUND = "아직 읽은 부분에는 그 내용이 없어요."
NOT_READ = "아직 다 읽은 쪽이 없어요. 몇 쪽 읽고 나서 물어봐 주세요."
CAPPED = "오늘은 여기까지 물어볼 수 있어요. 내일 다시 물어봐 주세요."
DOWN = "지금은 AI가 답하기 어려워요. 잠시 뒤에 다시 물어봐 주세요."
UPLOAD_NOTICE = "내 파일 내용 일부가 AI 서비스로 보내져요."


def min_score() -> float:
    """이보다 먼 조각은 '관련 없음'.

    진짜 임베딩(코사인 0.2 아래는 대개 딴 이야기)과 가짜(3-gram 해시)는 거리 감각이 다르다.
    """
    return 0.08 if get_settings().ai_provider == "fake" else 0.2


@dataclass
class Answer:
    kind: str  # ok | not_found | unread | capped | down
    text: str
    pages: list[int] = field(default_factory=list)  # 근거 쪽(1부터)
    building: bool = False  # 읽은 쪽 가운데 아직 살펴보지 못한 쪽이 남았다(다음 질문 때 이어서)
    log_id: int | None = None

    def as_dict(self) -> dict:
        return {
            "kind": self.kind,
            "answer": self.text,
            "pages": self.pages,
            "building": self.building,
            "id": self.log_id,
        }


# --- 하루 상한(다른 AI 기능과 같은 열쇠를 쓴다) -------------------------------------------------


def cap_key(user_id: int) -> str:
    return f"ai-day:{user_id}"


async def spend_daily(session: AsyncSession, user_id: int) -> bool:
    """오늘의 AI 답변 한 번을 쓴다. 상한(AI_DAILY_REQUESTS)을 넘었으면 False."""
    try:
        await ratelimit.check(session, cap_key(user_id), get_settings().ai_daily_requests, DAY_S, CAPPED)
    except ratelimit.RateLimited:
        return False
    return True


# --- 프롬프트와 답 다듬기 -------------------------------------------------------------------


def build_prompt(question: str, pieces: list[vectors.Piece], verified: int) -> str:
    """조각을 쪽 순서로 먼저, 질문을 마지막에. 조각 글자 수는 vectors.PART_CHARS 안팎이다."""
    body = "\n\n".join(
        f"[{p.page}쪽] {p.text.strip()}" for p in sorted(pieces, key=lambda p: (p.chunk_index, p.part))
    )
    scope = f"(독자는 1~{verified + 1}쪽까지 읽었어요. 위 조각은 그 안에서 찾은 거예요.)"
    if (lis := _listening.get()) is not None:
        lis.allowed = {p.page for p in pieces}  # 흘려 보내는 중이면 '보낸 쪽'을 알려 둔다(문장을 내보낼 기준)
    return f"{body}\n\n{scope}\n질문: {question}"


_PAREN = re.compile(r"\s*\(([^()]*?\d+\s*쪽[^()]*)\)")
_BARE = re.compile(r"(\d+)\s*쪽")


# 문장 끝 부호 뒤에 바로 붙은 괄호(‘…해요. (40쪽)’)는 그 문장의 근거라 앞 문장에 붙인다
_SENT = re.compile(r"[^.!?。\n]*(?:[.!?。]+(?:[ \t]*\([^()\n]*\))?|\n|$)")
_STOP = re.compile(r"[.!?。\n]")  # _SENT 의 문장 몸통이 멈추는 글자
_MARKS = re.compile(r"[.!?。]+")
_PAREN_OR_NL = re.compile(r"[()\n]")


def cites_of(sentence: str) -> list[int]:
    """문장에 나온 쪽 번호들 — '12쪽' · '(12 쪽)'."""
    return [int(n) for n in _BARE.findall(sentence)]


def sentence_ok(sentence: str, allowed: set[int]) -> bool:
    """문장 하나의 규칙: 보내지 않은 쪽 번호가 하나라도 나오면 문장째 버린다.

    번호만 '어느 쪽'으로 바꾸면 그 문장(뒤 내용일 수 있는 스포일러)이 그대로 남는다 —
    모델이 지어낸 쪽은 읽지 않은 곳일 수 있으니, 그 쪽을 말한 문장째로 버린다.
    쪽 번호가 없는 문장과 줄바꿈(지난 이야기 3줄 · 문단 나눔)은 남는다."""
    return all(n in allowed for n in cites_of(sentence))


def _sentence_end(buf: str) -> int | None:
    """buf 맨 앞 문장이 끝나는 자리 — 글 전체에 _SENT 를 돌렸을 때와 같은 자리. 뒤 글을 더 봐야 알면 None.

    '…해요.' 다음에 부호가 더 오거나 ' (12쪽)' 이 붙을 수 있어서, 그 뒤 글자를 보고서야 끝을 정한다."""
    m = _STOP.search(buf)
    if m is None:
        return None
    if m.group() == "\n":
        return m.end()
    marks = _MARKS.match(buf, m.start()).end()
    k = marks
    while k < len(buf) and buf[k] in " \t":
        k += 1
    if k == len(buf):
        return None
    if buf[k] != "(":
        return marks
    close = _PAREN_OR_NL.search(buf, k + 1)
    if close is None:
        return None
    return close.end() if close.group() == ")" else marks


def _settled(kept: str) -> int:
    """남긴 글 가운데 뒤에 무엇이 와도 다듬은 결과가 바뀌지 않는 앞부분의 길이.

    끝 공백(지워지거나 다음 공백과 합쳐진다)과, 아직 닫히지 않은 마지막 '(' 와 그 앞 공백
    (닫히면 쪽 표시 괄호로 다듬어진다)은 남겨 둔다. 그 앞은 _PAREN · 공백 정리가 혼자 끝난다."""
    cut = len(kept.rstrip())
    opened = kept.rfind("(")
    if opened > kept.rfind(")"):
        cut = min(cut, len(kept[:opened].rstrip()))
    return cut


def _tidy(text: str) -> str:
    text = _PAREN.sub(lambda m: f" ({m.group(1).strip()})", text)  # 괄호 앞 공백 정리
    return re.sub(r"[ \t]{2,}", " ", text)


class CiteFilter:
    """clean_cites 를 조각마다 — 받은 글(delta)을 넣으면, 끝이 온 문장 가운데 규칙을 통과한 것만 내준다.

    어떻게 잘라 넣어도 feed() … finish() 가 내준 글을 모두 이으면 clean_cites(전체) 의 글과 같다
    (clean_cites 가 이것으로 돈다). 보내지 않은 쪽을 말한 문장은 끝까지 와서 판정되기 전에는
    한 글자도 나가지 않는다. hold_on 문구가 남긴 문장에 나오면 그때부터는 아무것도 내주지 않는다
    (흘려 보내기에서 '찾지 못함' 답을 위해)."""

    def __init__(self, allowed: Iterable[int], hold_on: str | None = None) -> None:
        self.allowed = set(allowed)
        self.cited: list[int] = []
        self.held = False
        self._hold_on = hold_on
        self._raw = ""  # 아직 문장으로 끊지 못한 받은 글
        self._kept = ""  # 남긴 문장 가운데 아직 내주지 못한 꼬리
        self._started = False  # 이미 내준 글이 있다(맨 앞 공백은 처음에만 지운다)

    def feed(self, delta: str) -> str:
        self._raw += delta
        while (end := _sentence_end(self._raw)) is not None:
            self._take(self._raw[:end])
            self._raw = self._raw[end:]
        return self._release(final=False)

    def finish(self) -> str:
        for sent in _SENT.findall(self._raw):  # 글이 끝났다 — 남은 것은 _SENT 그대로 끊는다
            self._take(sent)
        self._raw = ""
        return self._release(final=True)

    def _take(self, sent: str) -> None:
        if not sentence_ok(sent, self.allowed):
            return
        self.cited.extend(cites_of(sent))
        if self._hold_on and self._hold_on in " ".join(sent.split()):
            self.held = True
        self._kept += sent

    def _release(self, final: bool) -> str:
        if self.held:
            return ""
        cut = len(self._kept) if final else _settled(self._kept)
        chunk, self._kept = self._kept[:cut], self._kept[cut:]
        out = _tidy(chunk)
        if not self._started:
            out = out.lstrip()
        if final:
            out = out.rstrip()
        self._started = self._started or bool(out)
        return out


def clean_cites(text: str, allowed: set[int]) -> tuple[str, list[int]]:
    """보낸 쪽만 근거로 남긴다. 보내지 않은 쪽 번호가 나온 문장은 통째로 지운다(sentence_ok).

    흘려 보내기와 같은 구현(CiteFilter)을 한 번에 돌린다 — 두 길의 답이 글자 하나까지 같다."""
    f = CiteFilter(allowed)
    out = f.feed(text) + f.finish()
    return out, sorted(set(f.cited))


# --- 묻기 ---------------------------------------------------------------------------------


async def ask(session: AsyncSession, user: User, book: Book, question: str) -> Answer:
    """부르는 쪽이 이미 확인했다: 로그인, can_read(book, user) — 올린 파일은 올린 사람만."""
    question = " ".join((question or "").split())[:MAX_QUESTION]
    verified = await social.verified_of(session, user.id, book.id)
    if verified < 0:
        return Answer("unread", NOT_READ)
    verified = min(verified, max(book.total_chunks - 1, 0))
    if not await spend_daily(session, user.id):
        return Answer("capped", CAPPED)
    try:
        built = await vectors.ensure_chunks(session, book, verified)
        query = (await ai.embed([question]))[0]
        pieces = await retrieval.find(session, book.id, verified, question, query, TOP_K, min_score())
        pieces = [p for p in pieces if p.chunk_index <= verified]  # 마지막 확인 — 뒤쪽 조각은 못 간다
        if not pieces:
            answer = Answer("not_found", NOT_FOUND, building=built.pending)
        else:
            res = await ai.chat(
                [{"role": "user", "content": build_prompt(question, pieces, verified)}],
                system=ASK_SYSTEM,
                max_tokens=400,
            )
            allowed = {p.page for p in pieces}
            text, cited = clean_cites(res.text, allowed)
            if not text or NOT_FOUND.rstrip(".") in text:
                answer = Answer("not_found", NOT_FOUND, building=built.pending)
            else:
                pages = cited or sorted(allowed)[:3]
                answer = Answer("ok", text, pages, building=built.pending)
    except ai.AIUnavailable:
        await session.rollback()
        return Answer("down", DOWN)
    answer.log_id = await _remember(session, user.id, book.id, question, answer)
    return answer


# --- 흘려 보내며 묻기 ------------------------------------------------------------------------


@dataclass
class _Listen:
    """흘려 보내는 묻기 한 번 — build_prompt 가 보낸 쪽을, ai.chat 이 답 조각을 여기에 둔다."""

    allowed: set[int] | None = None
    queue: asyncio.Queue = field(default_factory=asyncio.Queue)


_listening: contextvars.ContextVar[_Listen | None] = contextvars.ContextVar("rag_listening", default=None)
_END = object()


async def ask_stream(
    session: AsyncSession, user: User, book: Book, question: str
) -> AsyncIterator[tuple[str, dict]]:
    """ask() 를 그대로 돌리며 답을 문장 단위로 흘려 보낸다.

    내주는 것: ("text", {"text": …}) 여러 번, 끝에 ("done", Answer.as_dict()).
    검사(읽은 쪽 · 하루 상한) · 찾기 · 답 다듬기 · 저장(_remember)은 모두 ask() 가 한 번 한다
    — 두 길의 답이 같다.
    모델 조각은 CiteFilter 를 거쳐, 끝이 온 문장 가운데 clean_cites 가 남길 것만 나간다. 그래서 'ok' 면
    내보낸 글을 이은 것이 저장된 답과 같고, 보내지 않은 쪽을 말한 문장은 한 글자도 나가지 않는다.
    '아직 읽은 부분에는…' 이 나오면 그 문장부터 멈춘다(ask() 가 답을 그 문구로 바꾼다).
    'ok' 가 아니면 화면은 받은 글을 버리고 끝 이벤트의 답을 쓴다.
    부르는 쪽이 이미 확인했다: 로그인 · CSRF · can_read."""
    lis = _Listen()
    token = _listening.set(lis)
    try:
        with ai.streaming_to(lis.queue.put_nowait):  # 만드는 작업이 이 두 설정을 물려받는다
            task = asyncio.create_task(_ask_then_end(session, user, book, question, lis))
    finally:
        _listening.reset(token)
    filt: CiteFilter | None = None
    try:
        while (piece := await lis.queue.get()) is not _END:
            if filt is None:  # build_prompt 가 chat 보다 먼저 돈다 — 첫 조각 때는 보낸 쪽을 안다
                filt = CiteFilter(lis.allowed or set(), hold_on=NOT_FOUND.rstrip("."))
            if out := filt.feed(piece):
                yield "text", {"text": out}
        answer = await task
        if filt is not None and answer.kind == "ok" and (out := filt.finish()):
            yield "text", {"text": out}
        yield "done", answer.as_dict()
    finally:
        if not task.done():  # 받는 쪽이 떠났다 — 묻기도 멈춘다(저장 전이면 저장하지 않는다)
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


async def _ask_then_end(session: AsyncSession, user: User, book: Book, question: str, lis: _Listen) -> Answer:
    try:
        return await ask(session, user, book, question)
    finally:
        lis.queue.put_nowait(_END)


async def _remember(session: AsyncSession, user_id: int, book_id: int, question: str, a: Answer) -> int:
    row = AskLog(user_id=user_id, book_id=book_id, question=question, answer=a.text, pages=a.pages)
    session.add(row)
    await session.flush()
    old = (
        await session.scalars(
            select(AskLog.id)
            .where(AskLog.user_id == user_id, AskLog.book_id == book_id)
            .order_by(AskLog.id.desc())
            .offset(KEEP)
        )
    ).all()
    if old:
        await session.execute(delete(AskLog).where(AskLog.id.in_(old)))
    await session.commit()
    return row.id


async def recent(session: AsyncSession, user_id: int, book_id: int) -> list[AskLog]:
    """최근 문답(새것 먼저)."""
    return list(
        await session.scalars(
            select(AskLog)
            .where(AskLog.user_id == user_id, AskLog.book_id == book_id)
            .order_by(AskLog.id.desc())
            .limit(KEEP)
        )
    )


async def forget(session: AsyncSession, user_id: int, book_id: int) -> int:
    res = await session.execute(delete(AskLog).where(AskLog.user_id == user_id, AskLog.book_id == book_id))
    await session.commit()
    return res.rowcount or 0


def as_item(row: AskLog) -> dict:
    return {
        "id": row.id,
        "question": row.question,
        "answer": row.answer,
        "pages": list(row.pages or []),
        "found": bool(row.pages),
    }
