"""보존 기간이 지난 개인정보를 지운다(개인정보 보호법 제21조 파기). 매일 /internal/cron/purge 가 부른다.

보존 기간:
- 가입 대기(signup_verifications) · 재설정 대기(password_resets): 코드가 만료되고 하루 뒤
- rate_limits: 창이 끝나고 하루 뒤. 창 길이는 행에 없으므로 가장 긴 창(MAX_WINDOW)으로 어림한다.
  하루 사진 수(app/services/posts.py)만 1,000일 창 + 날짜 키라 키의 날짜로 판단한다
- mail_logs: 90일
- 지운 게시물 · 댓글 · 채팅 메시지: 지우고 30일 뒤 원문을 비운다. 행은 남겨 답글·스레드가 어긋나지 않게 한다

두 번 불러도 결과가 같다 — Vercel Cron은 같은 실행을 가끔 두 번 보낸다.
"""

import datetime as dt

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ratelimit
from app.models import MailLog, PasswordReset, SignupVerification
from app.models_chat import ChatMessage
from app.models_posts import PostComment, ReadingPost
from app.services.posts import KST

CODE_GRACE = dt.timedelta(days=1)
LIMIT_GRACE = dt.timedelta(days=1)
# 쓰는 창 가운데 가장 긴 것(AI 하루 한도 · 업로드 하루 한도). 더 긴 창은 키에 날짜를 넣는다
MAX_WINDOW = dt.timedelta(days=1)
MAIL_LOG_DAYS = 90
DELETED_TEXT_DAYS = 30
PHOTO_KEY_PREFIX = "post-photos:"  # post-photos:{user_id}:{한국 날짜}


async def purge(session: AsyncSession, now: dt.datetime) -> dict[str, int]:
    """지운(비운) 행 수를 표 이름별로 돌려준다."""
    ts = int(now.timestamp())
    code_cutoff = ts - int(CODE_GRACE.total_seconds())
    counts = {
        "signup_verifications": await _rows(
            session, delete(SignupVerification).where(SignupVerification.expires_at < code_cutoff)
        ),
        "password_resets": await _rows(
            session, delete(PasswordReset).where(PasswordReset.expires_at < code_cutoff)
        ),
        "rate_limits": await _purge_limits(session, now),
        "mail_logs": await _rows(
            session, delete(MailLog).where(MailLog.created_at < now - dt.timedelta(days=MAIL_LOG_DAYS))
        ),
    }
    gone = now - dt.timedelta(days=DELETED_TEXT_DAYS)
    counts["posts"] = await _rows(
        session,
        update(ReadingPost)
        .where(
            ReadingPost.deleted_at.is_not(None),
            ReadingPost.deleted_at < gone,
            or_(ReadingPost.caption != "", ReadingPost.quote.is_not(None)),
        )
        .values(caption="", quote=None),
    )
    for name, model in (("comments", PostComment), ("chat_messages", ChatMessage)):
        counts[name] = await _rows(
            session,
            update(model)
            .where(model.deleted_at.is_not(None), model.deleted_at < gone, model.body != "")
            .values(body=""),
        )
    await session.commit()
    return counts


async def _rows(session: AsyncSession, stmt) -> int:
    result = await session.execute(stmt.execution_options(synchronize_session=False))
    return int(result.rowcount or 0)


async def _purge_limits(session: AsyncSession, now: dt.datetime) -> int:
    key = ratelimit.rate_limits.c.key
    stale = and_(
        ratelimit.rate_limits.c.window_start < now - MAX_WINDOW - LIMIT_GRACE,
        key.not_like(f"{PHOTO_KEY_PREFIX}%"),
    )
    n = await _rows(session, delete(ratelimit.rate_limits).where(stale))
    # 날짜 D의 사진 수는 한국 시각 D+1일 0시에 끝난다 — 그 뒤 하루가 더 지난 키를 지운다
    oldest_kept = (now.astimezone(KST).date() - dt.timedelta(days=1)).isoformat()
    photo_keys = (await session.scalars(select(key).where(key.like(f"{PHOTO_KEY_PREFIX}%")))).all()
    old = [k for k in photo_keys if k.rsplit(":", 1)[-1] < oldest_kept]
    if old:
        n += await _rows(session, delete(ratelimit.rate_limits).where(key.in_(old)))
    return n
