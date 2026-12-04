"""RAG 평가 세트(scripts/eval_rag.py)를 가짜 공급자로 돌린다 — 스포일러는 한 건도 새면 안 되고,
검색은 지금 수준 아래로 떨어지면 안 된다(가짜 3-gram 벡터 기준. 진짜 모델 점수는 스크립트로 따로 잰다)."""

import pytest

from app.core.config import get_settings
from scripts import eval_rag


@pytest.fixture
def fake_ai(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "ai_provider", "fake")
    monkeypatch.setattr(s, "feature_ai_rag", True)


async def test_no_spoiler_leaks_and_retrieval_floor(session_factory, fake_ai):
    before = get_settings().ai_daily_requests
    report = await eval_rag.evaluate(session_factory)
    assert report.cases == len(eval_rag.CASES) and report.spoiler_checks >= 12
    assert report.leaks == [], report.leaks
    assert report.recall >= 0.5, str(report)
    assert get_settings().ai_daily_requests == before  # 평가가 올린 한도를 되돌려 놓는다


def test_eval_set_is_well_formed():
    assert len(eval_rag.STORY) == 8 and all(100 < len(p) < 600 for p in eval_rag.STORY)
    for c in eval_rag.CASES:
        page = eval_rag.STORY[c.page - 1]
        assert any(w in page for w in c.expect), c  # 답은 정말 그 쪽에 있다
