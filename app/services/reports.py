"""신고 — 한 줄 반응 · 대결방 공유 문장 · 사용자(reports 테이블)와 관리자 알림 메일.

게시물 · 댓글 · 채팅 · 모집 글 신고는 각자의 테이블에 그대로 두고, 여기서는 알림만 같이 쓴다.

- 볼 수 있는 것만 신고한다: 반응은 같은 책 대결방에 함께 있고 그 쪽이 열려 있어야(스포일러 가드),
  문장은 같은 방이고 봉인되지 않아야, 사용자는 차단한 사이가 아니어야 한다. 아니면 NotFound(404).
- 내 것은 신고할 수 없다. 같은 것을 두 번 신고하면 처음 것만 남긴다(조용히 성공).
- 관리자 알림은 종류마다 10분에 한 통 — 무엇을 신고했는지(글·채팅 원문)는 싣지 않고 화면 주소만 보낸다.
"""

import asyncio
import datetime as dt
import logging
from html import escape

import httpx
from sqlalchemy import case, delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ratelimit
from app.core.config import get_settings
from app.models import Book, RaceQuote, Reaction, Report, Room, User
from app.services import mail, social

log = logging.getLogger("haedok.reports")

REASONS = {"spam": "광고·도배", "abuse": "불쾌한 내용", "spoiler": "가리지 않은 스포일러", "other": "기타"}
USER_REASONS = {"spam": "광고·도배", "abuse": "괴롭힘·불쾌한 행동", "other": "기타"}
KINDS = {"reaction": "한 줄 반응", "quote": "공유 문장", "user": "사용자"}
REPORT_LIMIT, REPORT_MSG = 10, "신고를 너무 자주 보냈어요. 10분 뒤에 다시 해 주세요"


class NotFound(Exception):
    pass


class ReportError(ValueError):
    pass


def _reasons(kind: str) -> dict[str, str]:
    return USER_REASONS if kind == "user" else REASONS


async def _file(
    session: AsyncSession, me: User, kind: str, target_id: int, target_user_id: int, reason: str, excerpt: str
) -> bool:
    """한 줄 남긴다. 새로 남겼으면 True, 이미 신고했던 것이면 False."""
    if reason not in _reasons(kind):
        raise ReportError("신고 이유를 골라 주세요")
    await ratelimit.check(session, f"report:{me.id}", REPORT_LIMIT, ratelimit.WINDOW_S, REPORT_MSG)
    mine = (Report.kind == kind, Report.target_id == target_id, Report.reporter_id == me.id)
    if await session.scalar(select(Report.id).where(*mine)) is not None:
        return False
    session.add(
        Report(
            kind=kind,
            target_id=target_id,
            target_user_id=target_user_id,
            reporter_id=me.id,
            reason=reason,
            excerpt=excerpt[:280],
        )
    )
    try:
        await session.commit()
    except IntegrityError:  # 동시에 두 번 눌렀다
        await session.rollback()
        return False
    return True


async def report_reaction(session: AsyncSession, me: User, book: Book, reaction_id: int, reason: str) -> bool:
    r = await session.get(Reaction, reaction_id)
    if r is None or r.book_id != book.id:
        raise NotFound
    if r.user_id == me.id:
        raise ReportError("내 반응은 신고할 수 없어요")
    # reactions_for 와 같은 규칙으로 '내게 보이는 반응'만
    if r.user_id not in await social.circle(session, me.id, book.id):
        raise NotFound
    if not social.page_open(await social.verified_of(session, me.id, book.id), r.chunk_index):
        raise NotFound
    return await _file(session, me, "reaction", r.id, r.user_id, reason, r.body)


async def report_quote(session: AsyncSession, me: User, room: Room, quote_id: int, reason: str) -> bool:
    """room 은 이미 내가 들어 있는 방(api 의 _race_of 가 확인한다)."""
    q = await session.get(RaceQuote, quote_id)
    if q is None or q.room_id != room.id:
        raise NotFound
    if q.user_id == me.id:
        raise ReportError("내 문장은 신고할 수 없어요")
    if not social.page_open(await social.verified_of(session, me.id, room.book_id), q.chunk_index):
        raise NotFound  # 봉인된 문장(races.quotes)은 본문이 보이지 않는다
    return await _file(session, me, "quote", q.id, q.user_id, reason, q.body)


async def report_user(session: AsyncSession, me: User, user_id: int, reason: str) -> bool:
    from app.services import posts as posts_service  # 프로필과 같은 차단 규칙

    target = await session.get(User, user_id)
    if target is None:
        raise NotFound
    if target.id == me.id:
        raise ReportError("나를 신고할 수는 없어요")
    _, blocked = await posts_service.circle(session, me.id)
    if target.id in blocked:
        raise NotFound
    return await _file(session, me, "user", target.id, target.id, reason, target.nickname)


# ---------------------------------------------------------------- 관리자


async def _by_id(session: AsyncSession, model, ids: set[int]) -> dict:
    if not ids:
        return {}
    return {row.id: row for row in await session.scalars(select(model).where(model.id.in_(ids)))}


def _aware(t: dt.datetime | None) -> dt.datetime | None:
    return t.replace(tzinfo=dt.UTC) if t is not None and t.tzinfo is None else t


async def reported(session: AsyncSession, limit: int = 100) -> list[dict]:
    """신고가 들어온 대상 — 처리 안 한 것 먼저, 신고 많은 순. 지운 반응 · 문장도 신고 때의 글로 보여 준다."""
    rows = (
        await session.execute(
            select(
                Report.kind,
                Report.target_id,
                Report.target_user_id,
                func.count().label("n"),
                func.max(Report.created_at).label("last"),
                func.max(Report.excerpt).label("excerpt"),
                func.min(case((Report.resolved.is_(True), 1), else_=0)).label("done"),
            )
            .group_by(Report.kind, Report.target_id, Report.target_user_id)
            .order_by("done", func.count().desc(), func.max(Report.id).desc())
            .limit(limit)
        )
    ).all()
    if not rows:
        return []
    ids = {kind: {r.target_id for r in rows if r.kind == kind} for kind in KINDS}
    reactions = await _by_id(session, Reaction, ids["reaction"])
    quotes = await _by_id(session, RaceQuote, ids["quote"])
    books = await _by_id(session, Book, {r.book_id for r in reactions.values()})
    rooms = await _by_id(session, Room, {q.room_id for q in quotes.values()})
    people = await _by_id(session, User, {r.target_user_id for r in rows})
    tallies: dict[tuple[str, int], dict[str, int]] = {}
    for kind, target, reason in await session.execute(
        select(Report.kind, Report.target_id, Report.reason).where(
            Report.target_id.in_({r.target_id for r in rows})
        )
    ):
        label = _reasons(kind).get(reason, reason)
        tally = tallies.setdefault((kind, target), {})
        tally[label] = tally.get(label, 0) + 1
    out = []
    for r in rows:
        if r.kind == "reaction":
            live = reactions.get(r.target_id)
            book = books.get(live.book_id) if live else None
            where = f"{book.title if book else '?'} · {live.chunk_index + 1}쪽" if live else None
        elif r.kind == "quote":
            live = quotes.get(r.target_id)
            room = rooms.get(live.room_id) if live else None
            where = f"{room.name if room else '?'} · {live.chunk_index + 1}쪽" if live else None
        else:
            live = people.get(r.target_id)
            where = None
        who = people.get(r.target_user_id)
        out.append(
            {
                "kind": r.kind,
                "label": KINDS.get(r.kind, r.kind),
                "target_id": r.target_id,
                "excerpt": r.excerpt,
                "where": where,
                "gone": live is None,
                "user_id": r.target_user_id,
                "nickname": who.nickname if who else "(탈퇴)",
                "email": who.email if who else None,
                "reports": r.n,
                "last": _aware(r.last),
                "reasons": tallies.get((r.kind, r.target_id), {}),
                "resolved": bool(r.done),
            }
        )
    return out


async def admin_act(session: AsyncSession, kind: str, target_id: int, action: str) -> bool:
    """delete: 반응 · 문장을 지운다(되돌릴 수 없다) · resolve: 그대로 두고 처리 표시만.

    사용자는 지우지 않는다(계정 삭제는 /admin/users). 신고가 없는 대상이면 False.
    """
    about = (Report.kind == kind, Report.target_id == target_id)
    has = await session.scalar(select(Report.id).where(*about).limit(1))
    if has is None or action not in ("delete", "resolve") or (action == "delete" and kind == "user"):
        return False
    if action == "delete":
        model = Reaction if kind == "reaction" else RaceQuote
        await session.execute(delete(model).where(model.id == target_id))
    await session.execute(update(Report).where(*about).values(resolved=True))
    await session.commit()
    return True


# ---------------------------------------------------------------- 관리자 알림 메일

# 신고 종류 → (메일에 쓰는 이름, 관리자 화면 주소)
ALERTS = {
    "post": ("게시물", "/admin/posts"),
    "comment": ("댓글", "/admin/posts"),
    "chat": ("채팅 메시지", "/admin/chat-reports"),
    "recruit": ("모집 글", "/admin/together"),
    "reaction": ("한 줄 반응", "/admin/reports"),
    "quote": ("공유 문장", "/admin/reports"),
    "user": ("사용자", "/admin/reports"),
}


async def alert(session: AsyncSession, client: httpx.AsyncClient, kind: str, base: str = "") -> bool:
    """새 신고가 들어왔다고 ADMIN_EMAILS 에게 메일 — 종류마다 10분에 한 통.

    신고는 이미 저장된 뒤에 부른다. 무엇이 실패하든(DB · 메일) 삼키고 False — 신고 요청은 그대로 성공한다.
    메일에는 종류와 관리자 화면 주소만 싣는다. 신고된 글 · 채팅 원문 · 신고 사유는 넣지 않는다.
    """
    try:
        admins = sorted(get_settings().admin_email_set())
        if not admins or kind not in ALERTS:
            return False
        # rate_limits 를 같이 쓴다: 이 창에서 두 번째부터는 보내지 않는다(서버리스 인스턴스끼리도 공유)
        key = f"report-alert:{kind}"
        if await ratelimit.hit(session, key, 1, ratelimit.WINDOW_S) > 1:
            return False
        label, path = ALERTS[kind]
        url = get_settings().public_base(base) + path
        subject = f"[해독] 새 신고: {label}"
        text = (
            f"{label} 신고가 들어왔어요.\n관리자 화면에서 확인해 주세요: {url}\n"
            "10분 동안 들어오는 같은 종류의 신고는 이 메일 한 통으로 알려요."
        )
        html = (
            '<div style="font-family:sans-serif;line-height:1.6">'
            f"<p><b>{escape(label)}</b> 신고가 들어왔어요.</p>"
            f'<p><a href="{escape(url)}">관리자 화면에서 확인하기</a></p>'
            "<p>10분 동안 들어오는 같은 종류의 신고는 이 메일 한 통으로 알려요.</p></div>"
        )
        # 관리자 여러 명에게 동시에 보낸다 — 신고 응답이 메일 서버를 사람 수만큼 기다리지 않게
        results = await asyncio.gather(*(mail.deliver(client, a, subject, text, html) for a in admins))
        for admin, attempts in zip(admins, results, strict=True):
            await mail.record(session, admin, "report_alert", attempts)
        if not any(attempts[-1].ok for attempts in results):
            # 아무에게도 못 보냈으면 이 창의 카운트를 지워, 다음 신고가 다시 알림을 시도하게 한다
            await session.execute(delete(ratelimit.rate_limits).where(ratelimit.rate_limits.c.key == key))
            await session.commit()
            return False
        return True
    except Exception:  # 알림이 신고를 깨뜨리면 안 된다
        log.exception("신고 알림 메일 실패 (%s)", kind)
        try:
            await session.rollback()
        except Exception:
            log.exception("신고 알림 뒤 롤백 실패")
        return False
