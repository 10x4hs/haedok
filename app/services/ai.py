"""AI 호출 한곳 — 대화(chat)와 임베딩(embed).

특정 회사 SDK 에 묶이지 않도록 OpenAI 호환 HTTP API 를 httpx 로 직접 부른다(새 의존성 없음).
값싼 모델이면 무엇이든 주소·키·모델 이름만 설정하면 된다(app/core/config.py 의 ai_* 참고).

AI_PROVIDER=fake 는 키 없이 결정적으로 답하는 가짜다 — 테스트와 로컬 미리보기에서 쓴다.
모든 기능은 settings.ai_enabled 가 False 면 입구를 숨기고, 여기 함수는 AIUnavailable 을 던진다.
"""

from __future__ import annotations

import asyncio
import contextvars
import hashlib
import math
import time
from dataclasses import dataclass

import httpx

from app.core.config import get_settings


class AIUnavailable(RuntimeError):
    """AI 를 쓸 수 없다(설정 없음 · 공급자 오류 · 시간 초과). 화면은 조용히 대체 문구를 보여 준다."""


@dataclass
class ChatResult:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


def enabled() -> bool:
    return get_settings().ai_enabled


async def chat(
    messages: list[dict],
    *,
    system: str | None = None,
    max_tokens: int = 700,
    json_mode: bool = False,
    http: httpx.AsyncClient | None = None,
) -> ChatResult:
    """messages = [{"role": "user"|"assistant", "content": str}, …]. 답 한 개를 돌려준다."""
    s = get_settings()
    if not s.ai_enabled:
        raise AIUnavailable("AI 가 꺼져 있어요")
    if s.ai_provider == "fake":
        return _fake_chat(messages, system)
    body: dict = {
        "model": s.ai_chat_model,
        "messages": ([{"role": "system", "content": system}] if system else []) + messages,
        "max_tokens": max_tokens,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    data = await _post(s.ai_base_url, s.ai_api_key, "/chat/completions", body, http)
    try:
        text = data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as e:
        raise AIUnavailable("AI 응답을 읽지 못했어요") from e
    usage = data.get("usage") or {}
    return ChatResult(text.strip(), data.get("model", s.ai_chat_model),
                      int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0))


async def embed(texts: list[str], *, http: httpx.AsyncClient | None = None) -> list[list[float]]:
    """문장마다 길이 ai_embed_dim 의 단위 벡터. 순서는 입력과 같다."""
    s = get_settings()
    if not s.ai_enabled:
        raise AIUnavailable("AI 가 꺼져 있어요")
    if not texts:
        return []
    if s.ai_provider == "fake":
        return [_fake_vector(t, s.ai_embed_dim) for t in texts]
    out: list[list[float]] = []
    step = max(1, s.ai_embed_batch)  # 공급자마다 한 번에 받는 개수 제한이 있다
    for start in range(0, len(texts), step):
        batch = texts[start : start + step]
        body = {"model": s.ai_embed_model, "input": batch, "dimensions": s.ai_embed_dim}
        data = await _post(s.ai_embed_base_url or s.ai_base_url, s.ai_embed_api_key or s.ai_api_key,
                           "/embeddings", body, http)
        try:
            # 어떤 공급자(Gemini)는 index 0 을 빼고 보낸다 — 없으면 받은 순서로 본다
            rows = [r for _, r in sorted(enumerate(data["data"]), key=lambda t: t[1].get("index", t[0]))]
            out.extend(normalize(r["embedding"][: s.ai_embed_dim]) for r in rows)
        except (KeyError, TypeError) as e:
            raise AIUnavailable("임베딩 응답을 읽지 못했어요") from e
    return out


def normalize(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def cosine(a: list[float], b: list[float]) -> float:
    """둘 다 단위 벡터라 내적이 곧 코사인 유사도다."""
    return sum(x * y for x, y in zip(a, b, strict=True))


# 요청 하나가 AI 에 쓸 수 있는 시간의 끝(time.monotonic 기준). app.main 의 미들웨어가 요청마다 정한다.
# 없으면(스크립트 · 테스트) 제한 없이 호출마다의 ai_timeout_seconds 만 쓴다.
_deadline: contextvars.ContextVar[float | None] = contextvars.ContextVar("ai_deadline", default=None)
MIN_CALL_S = 2.0  # 남은 시간이 이보다 짧으면 부르지 않는다(어차피 못 받는다)


def start_budget(seconds: float | None = None) -> contextvars.Token:
    """이 요청의 AI 시간 예산을 시작한다 — 임베딩 · 답변 · 재시도 대기를 모두 합쳐 seconds 안에.

    서버리스 요청은 60초에 끊긴다(Vercel). 그 전에 우리가 먼저 멈춰 '잠시 뒤에 다시' 를 보여 준다."""
    budget = get_settings().ai_request_budget_seconds if seconds is None else seconds
    return _deadline.set(time.monotonic() + budget if budget > 0 else None)


def end_budget(token: contextvars.Token) -> None:
    _deadline.reset(token)


def _remaining() -> float | None:
    end = _deadline.get()
    return None if end is None else end - time.monotonic()


async def _post(base: str, key: str | None, path: str, body: dict, http: httpx.AsyncClient | None) -> dict:
    s = get_settings()
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    url = base.rstrip("/") + path
    for attempt in range(s.ai_retries + 1):
        left = _remaining()
        if left is not None and left < MIN_CALL_S:
            raise AIUnavailable("AI 에 쓸 시간이 다 됐어요")
        timeout = s.ai_timeout_seconds if left is None else min(s.ai_timeout_seconds, left)
        try:
            if http is not None:
                r = await http.post(url, json=body, headers=headers, timeout=timeout)
            else:
                async with httpx.AsyncClient(timeout=timeout) as c:
                    r = await c.post(url, json=body, headers=headers)
        except httpx.HTTPError as e:
            raise AIUnavailable("AI 서버에 닿지 못했어요") from e
        if r.status_code not in (429, 503) or attempt == s.ai_retries:
            break
        # 무료 요금제의 분당 한도 — 서버가 알려 준 만큼(없으면 조금씩 늘려) 기다렸다 다시 보낸다
        wait, left = _retry_after(r, attempt), _remaining()
        if left is not None and wait + MIN_CALL_S > left:
            break  # 기다렸다 다시 보낼 시간이 없다 — 지금 받은 429 · 503 으로 끝낸다
        await asyncio.sleep(wait)
    if r.status_code >= 400:
        raise AIUnavailable(f"AI 서버가 {r.status_code} 를 돌려줬어요")
    try:
        data = r.json()
    except ValueError as e:
        raise AIUnavailable("AI 응답이 JSON 이 아니에요") from e
    if not isinstance(data, dict):
        raise AIUnavailable("AI 응답 모양이 달라요")
    return data


def _retry_after(r: httpx.Response, attempt: int) -> float:
    try:
        wait = float(r.headers.get("retry-after", ""))
    except ValueError:
        wait = 2.0 * (2**attempt)
    return min(max(wait, 0.5), get_settings().ai_retry_max_seconds)


# --- 가짜 공급자: 같은 입력엔 늘 같은 출력 ---------------------------------------------


def _fake_vector(text: str, dim: int) -> list[float]:
    """글자 3-gram 해시를 쌓은 벡터 — 비슷한 글은 비슷한 방향을 가리켜 추천·검색 테스트가 의미 있다."""
    v = [0.0] * dim
    t = " " + " ".join(text.lower().split()) + " "
    for i in range(max(1, len(t) - 2)):
        h = int.from_bytes(hashlib.blake2b(t[i : i + 3].encode(), digest_size=8).digest(), "big")
        v[h % dim] += 1.0 if (h >> 32) & 1 else -1.0
    return normalize(v)


def _fake_chat(messages: list[dict], system: str | None) -> ChatResult:
    last = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
    text = f"(예시 답변) {str(last)[:120]}"
    return ChatResult(text, "fake", len(str(system or "")) + len(str(last)), len(text))
