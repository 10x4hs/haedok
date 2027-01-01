"""DB 고정창(fixed window) 속도 제한 — 서버리스에서도 인스턴스 사이에 공유된다.

rate_limits(key PK, window_start, count) 한 행이 (키, 현재 창)의 횟수다.
INSERT … ON CONFLICT DO UPDATE 한 문장으로 올리므로 동시에 눌러도 횟수가 새지 않는다.
SQLite(로컬·테스트)와 Postgres(운영) 둘 다 같은 문법을 지원한다.
"""

import time
from datetime import UTC, datetime

from sqlalchemy import Column, DateTime, Integer, String, Table, case, delete, or_, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import Base

rate_limits = Table(
    "rate_limits",
    Base.metadata,
    Column("key", String(200), primary_key=True),
    Column("window_start", DateTime(timezone=True), nullable=False),
    Column("count", Integer, nullable=False),
)


class RateLimited(Exception):
    """한도를 넘었다. message는 화면의 폼 오류 자리에 그대로 보여 준다."""

    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.message, self.retry_after = message, retry_after


def _now() -> float:  # 테스트에서 바꿔 창을 넘긴다
    return time.time()


async def hit(session: AsyncSession, key: str, limit: int, window_s: int) -> int:
    """key의 현재 창 횟수를 1 올리고 돌려준다. 호출한 쪽이 limit과 비교한다."""
    now = _now()
    start = datetime.fromtimestamp(now - (now % window_s), UTC)
    dialect = session.bind.dialect.name if session.bind is not None else "sqlite"
    insert = postgresql.insert if dialect == "postgresql" else sqlite.insert
    stmt = insert(rate_limits).values(key=key, window_start=start, count=1)
    stmt = stmt.on_conflict_do_update(
        index_elements=[rate_limits.c.key],
        set_={
            "count": case(
                (rate_limits.c.window_start == stmt.excluded.window_start, rate_limits.c.count + 1), else_=1
            ),
            "window_start": stmt.excluded.window_start,
        },
    )
    await session.execute(stmt)
    count = await session.scalar(select(rate_limits.c.count).where(rate_limits.c.key == key))
    await session.commit()
    return int(count or 0)


async def used(session: AsyncSession, key: str, window_s: int) -> int:
    """key의 지금 창 횟수(올리지 않고 보기만)."""
    now = _now()
    start = datetime.fromtimestamp(now - (now % window_s), UTC)
    row = (await session.execute(
        select(rate_limits.c.count, rate_limits.c.window_start).where(rate_limits.c.key == key)
    )).first()
    if row is None:
        return 0
    ws = row.window_start if row.window_start.tzinfo else row.window_start.replace(tzinfo=UTC)
    return int(row.count) if ws == start else 0


async def check(session: AsyncSession, key: str, limit: int, window_s: int, message: str) -> None:
    """한도를 넘으면 RateLimited. 넘지 않으면 조용히 지나간다."""
    count = await hit(session, key, limit, window_s)
    if count > limit:
        now = _now()
        raise RateLimited(message, retry_after=int(window_s - (now % window_s)) or 1)


def client_ip(request) -> str:
    """Vercel·프록시 뒤에서는 x-forwarded-for의 첫 주소가 실제 클라이언트다."""
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "")


# --- 적용 규칙 (10분 창) ---
WINDOW_S = 600
LOGIN_LIMIT = 10  # 이메일+IP
SIGNUP_EMAIL_LIMIT = 5
SIGNUP_IP_LIMIT = 20
JOIN_LIMIT = 30  # 사용자
# 이메일 하나에 IP와 상관없이 1시간 동안 틀린 횟수 — IP를 바꿔 가며 한 계정을 두드리는 것을 막는다.
# 틀린 시도만 센다(맞게 들어오는 본인은 세지 않는다). 남이 일부러 채워도 재설정을 마치면 풀린다
LOGIN_EMAIL_LIMIT = 30
LOGIN_EMAIL_WINDOW_S = 3600

LOGIN_MSG = "로그인을 너무 여러 번 시도했어요. 10분 뒤에 다시 해 주세요"
LOGIN_EMAIL_MSG = (
    "이 이메일로 로그인을 너무 여러 번 틀렸어요. 1시간 뒤에 다시 하거나 비밀번호를 재설정해 주세요"
)
SIGNUP_MSG = "인증 메일을 너무 자주 요청했어요. 10분 뒤에 다시 해 주세요"
JOIN_MSG = "대결 참가를 너무 자주 시도했어요. 10분 뒤에 다시 해 주세요"


def _login_email_key(email: str) -> str:
    return f"login-email:{email.strip().lower()}"


async def check_login(session: AsyncSession, email: str, ip: str, known_device: bool = False) -> None:
    """이메일+IP 10분 10번(모든 시도) · 이메일 1시간 30번(틀린 시도만, login_failed가 센다).

    전에 이 이메일로 로그인했던 기기(auth.known_device)는 이메일 상한을 건너뛴다. 남이 내 이메일로 일부러
    틀려 상한을 채워도 내 기기는 막히지 않게 — OWASP Authentication Cheat Sheet의 기기 쿠키 방식."""
    await check(session, f"login:{email.strip().lower()}|{ip}", LOGIN_LIMIT, WINDOW_S, LOGIN_MSG)
    if known_device:
        return
    if await used(session, _login_email_key(email), LOGIN_EMAIL_WINDOW_S) >= LOGIN_EMAIL_LIMIT:
        now = _now()
        retry = int(LOGIN_EMAIL_WINDOW_S - (now % LOGIN_EMAIL_WINDOW_S)) or 1
        raise RateLimited(LOGIN_EMAIL_MSG, retry_after=retry)


async def login_failed(session: AsyncSession, email: str) -> None:
    await hit(session, _login_email_key(email), LOGIN_EMAIL_LIMIT, LOGIN_EMAIL_WINDOW_S)


async def clear_login_failures(session: AsyncSession, email: str) -> None:
    """비밀번호 재설정을 마쳤으면(메일함을 가진 본인) 이메일 상한을 푼다. 커밋은 부른 쪽이 한다."""
    await session.execute(delete(rate_limits).where(rate_limits.c.key == _login_email_key(email)))


async def check_signup(session: AsyncSession, email: str, ip: str) -> None:
    """가입·재발송 공통: 이메일별 5번, IP별 20번."""
    await check(session, f"signup-ip:{ip}", SIGNUP_IP_LIMIT, WINDOW_S, SIGNUP_MSG)
    await check(session, f"signup:{email.strip().lower()}", SIGNUP_EMAIL_LIMIT, WINDOW_S, SIGNUP_MSG)


async def check_join(session: AsyncSession, user_id: int) -> None:
    await check(session, f"join:{user_id}", JOIN_LIMIT, WINDOW_S, JOIN_MSG)


async def forget_email(session: AsyncSession, email: str) -> None:
    """키에 이메일이 들어간 행을 지운다(탈퇴). 커밋은 부른 쪽이 한다.

    이메일이 들어가는 키: login:{email}|{ip} · login-email:{email} · signup:{email} ·
    reset:{email}(app/web.py 재설정). 나머지 키는 IP나 사용자 id라 이메일이 없다 —
    보존 기간이 지나면 retention.purge가 지운다.
    """
    email = email.strip().lower()
    key = rate_limits.c.key
    await session.execute(
        delete(rate_limits).where(
            or_(
                key.in_([f"signup:{email}", f"reset:{email}", _login_email_key(email)]),
                key.startswith(f"login:{email}|", autoescape=True),
            )
        )
    )
