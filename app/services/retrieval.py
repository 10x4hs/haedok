"""책에게 물어보기의 조각 찾기 — 뜻이 가까운 조각(벡터)과 글자가 같은 조각(낱말 겹침)을 함께 본다.

벡터 검색은 이름 · 숫자처럼 '글자가 꼭 같아야 하는' 질문에 약하다. 그래서 같은 조각을 두 번 줄 세운다.

- 벡터: vectors.nearest_pieces 가 이 책의 '읽은 쪽까지' 조각을 질문 임베딩과 가까운 순으로 준다
  (SQLite · Postgres 의 차이는 거기서만 안다). 조각 글도 함께 받으니 DB 를 따로 읽지 않는다.
- 낱말: 같은 조각을 글자 2~3-gram BM25 로 센다. 형태소 분석기 없이도 조사가 붙은 한국어
  ('도윤이' · '도윤은' · '도윤의')가 '도윤'에서 겹친다. 파이썬으로 조각 수만큼만 센다.
- 합치기: 두 순위를 RRF(순위마다 1/(RRF_K+순위) 를 더한다)로 합쳐 앞에서 k 개를 고른다.
  코사인과 BM25 는 크기가 달라도 순위만 쓰니 서로 맞출 필요가 없다.
- 관련 없음: 벡터 유사도가 floor 이상이거나 낱말 겹침(overlap)이 LEX_FLOOR 이상인 조각만 고른다.
  둘 다 없으면 빈 목록 → 부르는 쪽(rag.ask)이 AI 를 부르지 않고 '아직 읽은 부분에는 그 내용이 없어요'.
- 스포일러: 두 신호 모두 upto 쪽까지의 조각만 본다. 낱말의 희귀도(idf)도 읽은 조각에서만 세므로
  뒤쪽 글은 점수에도 끼어들지 않는다. 돌려주기 전에 한 번 더 거른다.

AI_HYBRID_SEARCH=false 면 예전처럼 벡터만 쓴다 — 코드를 고치지 않고 설정으로 끌 수 있다.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.services import vectors

POOL = 5_000  # 한 번에 줄 세우는 조각 수 상한 — 한 쪽이 서너 조각이니 보통 책 한 권 전체
RRF_K = 60  # RRF 상수(흔히 쓰는 값). 클수록 앞 순위끼리의 차이를 덜 탄다
# 낱말 겹침이 이보다 작으면 '관련 없음'. 평가 세트(scripts/eval_rag.py)의 답 쪽은 대개 1 을 넘고,
# README 같은 딴 글에 이야기 질문을 던지면 0.55 를 넘지 않았다
LEX_FLOOR = 0.75
MAX_GRAMS = 80  # 아주 긴 질문은 앞쪽 n-gram 만 본다(조각 수 × n-gram 수만큼 센다)
BM25_K1, BM25_B = 1.2, 0.75

_WORD = re.compile(r"[^\W_]+")  # 글자 · 숫자 덩어리 — 띄어쓰기와 문장 부호에서 끊는다
# 물음말로 시작하는 낱말('어떻게' · '누구야' · '무엇으로')은 책 글과 겹쳐도 근거가 아니다
_ASKING = ("누구", "누가", "무엇", "뭐", "뭘", "무슨", "어디", "언제", "어떻게", "어떤", "어느", "얼마", "몇")


def words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def query_grams(question: str) -> list[str]:
    """질문 낱말마다 글자 2-gram · 3-gram(낱말 안에서만 — 띄어쓰기를 넘는 n-gram 은 만들지 않는다).

    한 글자 낱말('왜' · '섬')은 n-gram 이 없다 — 한 글자는 어디에나 있어 근거가 되지 못한다.
    """
    out: dict[str, None] = {}
    for w in words(question):
        if w.startswith(_ASKING):
            continue
        for n in (2, 3):
            for i in range(len(w) - n + 1):
                out[w[i : i + n]] = None
    return list(out)[:MAX_GRAMS]


@dataclass
class Lexical:
    score: float  # BM25 — 줄 세우기용
    overlap: float  # 겹친 n-gram 무게의 합 / 가장 큰 idf — '관련 있나'를 LEX_FLOOR 와 비교한다


def lexical(question: str, texts: list[str]) -> list[Lexical]:
    """texts(조각 글)마다 질문과 낱말이 얼마나 겹치나. 순서는 texts 와 같다.

    n-gram 무게 = idf × (길이 - 1) / 2 — 3-gram 은 1, 2-gram 은 반. 긴 겹침일수록 같은 낱말이고,
    3-gram 이 겹치면 그 안의 2-gram 둘도 겹치니 '갈매기호' 같은 이름은 저절로 무거워진다.
    idf 는 texts 안에서만 센다 — 여러 조각에 흔한 낱말('하는' · '사람')은 가볍다.
    overlap 은 겹친 무게의 합을 가장 큰 idf(어느 조각에도 없는 n-gram 의 값)로 나눈 것이라
    조각이 몇 개든 비슷한 눈금이다. 계산은 조각 수 × n-gram 수 번의 str.count.
    """
    grams = query_grams(question)
    n = len(texts)
    if not grams or not n:
        return [Lexical(0.0, 0.0) for _ in texts]
    docs = [" ".join(words(t)) for t in texts]
    tfs = [{g: c for g in grams if (c := d.count(g))} for d in docs]
    df = Counter(g for tf in tfs for g in tf)
    weight = {g: math.log(1 + (n - f + 0.5) / (f + 0.5)) * (len(g) - 1) / 2 for g, f in df.items()}
    top = math.log(2 * n + 2)  # df = 0 일 때의 idf
    avg = sum(len(d) for d in docs) / n or 1.0
    out = []
    for d, tf in zip(docs, tfs, strict=True):
        norm = BM25_K1 * (1 - BM25_B + BM25_B * len(d) / avg)
        score = sum(weight[g] * c * (BM25_K1 + 1) / (c + norm) for g, c in tf.items())
        out.append(Lexical(score, sum(weight[g] for g in tf) / top))
    return out


def fuse(pool: list[vectors.Piece], question: str, k: int, floor: float) -> list[vectors.Piece]:
    """pool(벡터 유사도 순 — 가까운 것 먼저)을 낱말 순위와 RRF 로 합쳐 관련 있는 k 개.

    낱말이 하나도 겹치지 않으면 순서 · 고르는 조각 모두 벡터만 쓸 때와 같다.
    """
    lex = lexical(question, [p.text for p in pool])
    rrf = [1 / (RRF_K + rank) for rank in range(1, len(pool) + 1)]
    by_lex = sorted((i for i, x in enumerate(lex) if x.score > 0), key=lambda i: -lex[i].score)
    for rank, i in enumerate(by_lex, 1):
        rrf[i] += 1 / (RRF_K + rank)
    keep = [i for i, p in enumerate(pool) if p.score >= floor or lex[i].overlap >= LEX_FLOOR]
    keep.sort(key=lambda i: (-rrf[i], i))  # 같으면 벡터 순위대로
    return [pool[i] for i in keep[:k]]


async def find(
    session: AsyncSession,
    book_id: int,
    upto: int,
    question: str,
    query: list[float],
    k: int,
    floor: float,
) -> list[vectors.Piece]:
    """이 책 upto 쪽(0부터)까지의 조각 가운데 질문과 관련 있는 k 개(관련 순). 없으면 빈 목록.

    query 는 질문의 임베딩, floor 는 벡터만으로 '관련 있음'이 되는 코사인 유사도(rag.min_score).
    """
    if not get_settings().ai_hybrid_search:
        hits = await vectors.nearest_pieces(session, book_id, upto, query, k)
        return [p for p in hits if p.chunk_index <= upto and p.score >= floor]
    pool = await vectors.nearest_pieces(session, book_id, upto, query, POOL)
    pool = [p for p in pool if p.chunk_index <= upto]  # nearest_pieces 도 거르지만 한 번 더
    return [p for p in fuse(pool, question, k, floor) if p.chunk_index <= upto]
