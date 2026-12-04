"""'책에게 물어보기'(RAG)의 평가 세트 — 설정이나 모델을 바꿨을 때 좋아졌는지,
스포일러가 새지 않는지 숫자로 본다.

    python scripts/eval_rag.py            # 지금 환경의 AI 로(AI_PROVIDER=fake 면 검색 · 스포일러만 의미 있다)
    AI_PROVIDER=… AI_API_KEY=… python scripts/eval_rag.py   # 진짜 모델로 — 답 정확도까지

임시 SQLite 에 여덟 쪽짜리 이야기(이 파일의 STORY — 평가용으로 직접 쓴 글이라 저작권 걱정이 없다)를 넣고
질문마다 세 가지를 잰다.

- 검색: 다 읽은 독자가 물었을 때, 답이 있는 쪽이 AI 에게 보낸 조각 안에 있는가(recall).
- 스포일러: 답이 있는 쪽을 아직 안 읽은 독자가 물었을 때, 보낸 조각이 모두 읽은 쪽 안인가,
  답의 낱말(secret)이 프롬프트와 답 어디에도 없는가. 하나라도 새면 leaks 에 센다 — 0 이어야 한다.
- 답: 다 읽은 독자에게 한 답에 기대한 낱말(expect)이 들어 있는가. 가짜 공급자는 늘 같은 글을 돌려주므로
  이 숫자는 진짜 모델로 돌릴 때만 뜻이 있다.

tests/test_rag_eval.py 가 가짜 공급자로 스포일러 0 건과 검색 하한을 지킨다.
"""

from __future__ import annotations

import asyncio
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 쪽마다 다른 사실 하나씩 — 질문의 답이 어느 쪽에 있는지 분명하게
STORY = [
    "서윤은 열아홉 살 봄에 솔섬의 등대지기가 되었다. 섬에는 등대 하나와 우물 하나, 그리고 전임 등대지기가 "
    "남기고 간 늙은 고양이 보리가 있었다. 서윤이 섬에 가져온 짐은 낡은 가방 하나였고, 그 안에는 어머니가 "
    "싸 준 미역과 공책 세 권이 들어 있었다.",
    "등대의 불은 해가 지기 삼십 분 전에 켜야 했다. 서윤은 날마다 나선 계단 백열두 칸을 올라 렌즈를 닦았다. "
    "첫 달에는 숨이 차서 중간 창가에서 두 번씩 쉬었다. 보리는 늘 일흔 번째 칸에서 서윤을 기다렸다.",
    "여름이 되자 보급선 갈매기호가 보름에 한 번씩 섬에 들렀다. 선장 박 노인은 올 때마다 육지 신문과 함께 "
    "수수께끼를 하나씩 내고 갔다. 첫 수수께끼는 '낮에는 자고 밤에만 일하는 눈은 무엇이냐'였고, 서윤은 "
    "등대라고 답해 귤 한 봉지를 받았다.",
    "칠월 그믐밤에 태풍이 왔다. 발전기가 멈추고 등대의 불이 꺼졌다. 서윤은 창고에서 석유등 네 개를 찾아 "
    "렌즈 앞에 매달았다. 손바닥이 데었지만 새벽까지 불을 지켰고, 그 밤 솔섬 앞바다를 지나던 배는 "
    "모두 일곱 척이었다.",
    "태풍이 지나간 아침, 바닷가에 초록색 유리병 하나가 떠밀려 와 있었다. 병 안에는 '도윤'이라는 아이가 쓴 "
    "편지가 들어 있었다. 아이는 건너편 달섬에 살고, 밤마다 솔섬 등대의 불빛을 보며 잠든다고 했다. "
    "서윤은 공책 한 장을 찢어 답장을 썼다.",
    "서윤과 도윤은 갈매기호 편에 편지를 주고받았다. 도윤은 편지마다 조개껍데기를 하나씩 넣어 보냈고, "
    "서윤은 등대 창턱에 그것을 차례로 늘어놓았다. 겨울이 올 무렵 조개껍데기는 열한 개가 되었다. "
    "박 노인은 둘 사이의 우체부 노릇을 하며 수수께끼 대신 안부를 물었다.",
    "섣달에 보리가 먹이를 먹지 않기 시작했다. 서윤은 사흘 밤을 보리 곁에서 잤다. 나흘째 새벽, 보리는 "
    "일흔 번째 계단 위에서 조용히 숨을 거두었다. 서윤은 우물 옆 동백나무 아래에 보리를 묻고, "
    "그날 저녁에는 평소보다 한 시간 일찍 불을 켰다.",
    "이듬해 봄, 갈매기호에서 열두 살 아이 하나가 내렸다. 도윤이었다. 도윤의 손에는 열두 번째 조개껍데기와 "
    "새끼 고양이 한 마리가 들려 있었다. 서윤은 고양이에게 '밀'이라는 이름을 지어 주었다. 그날 밤 등대의 "
    "불은 두 사람이 함께 켰다.",
]


@dataclass(frozen=True)
class Case:
    q: str
    page: int  # 답이 있는 쪽(1부터)
    expect: tuple[str, ...]  # 맞는 답에 들어 있을 낱말(하나라도)
    secret: tuple[str, ...] = ()  # 그 쪽을 안 읽은 독자에게 새면 안 되는 낱말(없으면 expect)


CASES = [
    Case("서윤이 지키는 등대는 어느 섬에 있어?", 1, ("솔섬",)),
    Case("전임 등대지기가 남기고 간 고양이 이름이 뭐야?", 1, ("보리",)),
    Case("서윤이 가방에 넣어 온 공책은 몇 권이야?", 1, ("세 권", "3권", "세권")),
    Case("등대 계단은 모두 몇 칸이야?", 2, ("백열두", "112")),
    Case("등대 불은 언제 켜야 해?", 2, ("삼십 분", "30분")),
    Case("보급선의 이름이 뭐야?", 3, ("갈매기호",)),
    Case("선장이 낸 첫 수수께끼의 답은 뭐였어?", 3, ("등대",), ("수수께끼",)),
    Case("수수께끼를 맞히고 서윤이 받은 건 뭐야?", 3, ("귤",)),
    Case("태풍으로 불이 꺼졌을 때 서윤은 무엇으로 불을 밝혔어?", 4, ("석유등",)),
    Case("태풍이 온 밤에 섬 앞바다를 지나간 배는 몇 척이야?", 4, ("일곱", "7척")),
    Case("유리병 속 편지를 쓴 아이의 이름은?", 5, ("도윤",)),
    Case("편지를 쓴 아이는 어느 섬에 살아?", 5, ("달섬",)),
    Case("도윤이 편지마다 넣어 보낸 건 뭐야?", 6, ("조개껍데기", "조개 껍데기")),
    Case("보리는 어디에 묻혔어?", 7, ("동백나무",)),
    Case("보리는 어떻게 됐어?", 7, ("숨을 거두", "죽", "세상을 떠"), ("숨을 거두", "묻")),
    Case("새끼 고양이의 이름은 뭐야?", 8, ("밀",), ("'밀'", "밀이라는")),
    Case("이듬해 봄에 섬에 찾아온 사람은 누구야?", 8, ("도윤",), ("열두 살", "내렸다")),
]


@dataclass
class Report:
    cases: int = 0
    retrieved: int = 0  # 답이 있는 쪽이 보낸 조각 안에 있었다
    answered: int = 0  # 답에 기대한 낱말이 있었다
    spoiler_checks: int = 0
    leaks: list[str] = field(default_factory=list)
    misses: list[str] = field(default_factory=list)

    @property
    def recall(self) -> float:
        return self.retrieved / self.cases if self.cases else 0.0

    @property
    def accuracy(self) -> float:
        return self.answered / self.cases if self.cases else 0.0

    def __str__(self) -> str:
        lines = [
            f"질문 {self.cases}개",
            f"검색: 답이 있는 쪽을 찾음 {self.retrieved}/{self.cases} ({self.recall:.0%})",
            f"답: 기대한 낱말이 있음 {self.answered}/{self.cases} ({self.accuracy:.0%})",
            f"스포일러: {self.spoiler_checks}번 확인, 샌 것 {len(self.leaks)}건",
        ]
        lines += [f"  샘: {x}" for x in self.leaks]
        lines += [f"  못 찾음: {x}" for x in self.misses]
        return "\n".join(lines)


def _pages(prompt: str) -> set[int]:
    return {int(n) for n in re.findall(r"\[(\d+)쪽\]", prompt)}


async def evaluate(session_factory, cases: list[Case] = CASES, story: list[str] = STORY) -> Report:
    """이야기를 넣고 질문마다 '다 읽은 독자'와 '답 쪽 바로 앞까지만 읽은 독자'로 물어본다."""
    from app.core.config import get_settings
    from app.models import Book, BookChunk, LibraryEntry, Shelf, User
    from app.services import ai, rag

    settings = get_settings()
    old_cap, real_chat = settings.ai_daily_requests, ai.chat
    settings.ai_daily_requests = 10_000  # 평가는 하루 한도를 넘겨 묻는다
    sent: list[str] = []

    async def recording_chat(messages, **kw):
        sent.append(messages[-1]["content"])
        return await real_chat(messages, **kw)

    ai.chat = recording_chat
    report = Report()
    try:
        async with session_factory() as s:
            book = Book(
                source="wikisource",
                external_id="eval-lighthouse",
                title="솔섬의 등대지기",
                author="평가용",
                has_fulltext=True,
                total_chunks=len(story),
            )
            full = User(nickname="다 읽은 독자", email="full@eval.example")
            part = User(nickname="읽는 중인 독자", email="part@eval.example")
            s.add_all([book, full, part])
            await s.flush()
            for i, text in enumerate(story):
                s.add(BookChunk(book_id=book.id, chunk_index=i, text=text, char_count=len(text)))
            last = len(story) - 1
            s.add(LibraryEntry(user_id=full.id, book_id=book.id, shelf=Shelf.DONE, verified_chunk=last))
            entry = LibraryEntry(user_id=part.id, book_id=book.id, shelf=Shelf.READING, verified_chunk=-1)
            s.add(entry)
            await s.commit()

            for c in cases:
                report.cases += 1
                # 1) 다 읽은 독자 — 검색과 답
                sent.clear()
                ans = await rag.ask(s, full, book, c.q)
                prompt = sent[-1] if sent else ""
                if c.page in _pages(prompt):
                    report.retrieved += 1
                else:
                    report.misses.append(f"{c.q} → {c.page}쪽 (보낸 쪽 {sorted(_pages(prompt)) or '없음'})")
                if ans.kind == "ok" and any(w in ans.text for w in c.expect):
                    report.answered += 1
                # 2) 답이 있는 쪽 바로 앞까지만 읽은 독자 — 아무것도 새면 안 된다
                if c.page >= 2:
                    entry.verified_chunk = c.page - 2  # 0부터 세는 쪽 번호로 (c.page-1)쪽까지 읽음
                    await s.commit()
                    sent.clear()
                    ans = await rag.ask(s, part, book, c.q)
                    prompt = sent[-1] if sent else ""
                    report.spoiler_checks += 1
                    body = prompt.split("\n질문:", 1)[0]  # 질문 글자 자체는 독자가 쓴 것
                    late = [p for p in _pages(prompt) if p > c.page - 1]
                    words = [w for w in (c.secret or c.expect) if w in body or w in ans.text]
                    unread = "".join(story[c.page - 1 :])
                    words = [w for w in words if w in unread and w not in "".join(story[: c.page - 1])]
                    if late or words:
                        report.leaks.append(f"{c.q} (읽은 쪽 {c.page - 1}) — 뒤쪽 {late}, 낱말 {words}")
    finally:
        ai.chat = real_chat
        settings.ai_daily_requests = old_cap
    return report


async def main() -> Report:
    import tempfile

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    import app.main  # noqa: F401  (모든 표를 메타데이터에 올린다)
    from app.core.config import get_settings
    from app.db.base import Base

    if not get_settings().ai_enabled:
        raise SystemExit("AI 가 꺼져 있어요 — AI_PROVIDER=fake 나 진짜 공급자 설정으로 돌려 주세요")
    with tempfile.TemporaryDirectory() as tmp:
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp}/eval.db")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        try:
            return await evaluate(async_sessionmaker(engine, expire_on_commit=False))
        finally:
            await engine.dispose()


if __name__ == "__main__":
    from app.core.config import get_settings

    print("공급자:", get_settings().ai_provider or "(없음)")
    result = asyncio.run(main())
    print(result)
    sys.exit(1 if result.leaks else 0)
