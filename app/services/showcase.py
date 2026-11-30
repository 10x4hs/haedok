"""샘플 독자 12명과 공개 게시물 52개를 심는다 — 처음 온 사람도 커뮤니티가 살아 있는 모습을 보게.

관리자 화면(/admin → 샘플 독자)의 '샘플 넣기' 버튼이 실제 서버에서 이 seed() 를 부른다(app/admin.py).
로컬 DB 에는 scripts/seed_showcase.py 로도 심는다. 내용(독자 · 소개 · 게시물 · 댓글 말투)은 showcase_data.py.

- 샘플 계정 = 이메일이 @sample.haedok.app(app.services.sample). 비밀번호가 없어 로그인할 수 없다.
- 사진 · 프로필 사진은 미리 그려 앱에 같이 싣는다: app/data/showcase/photos/<표지>-<장면>.jpg
  (scripts/showcase_photos.py), app/data/showcase/avatars/<slug>.jpg(scripts/seed_showcase.py --avatars).
- 게시물은 모두 공개(visibility="all"), 최근 3주에 흩어 두고 그중 6개는 최근 24시간.
  사진은 서버와 똑같이 post_photos.check_upload 로 검사해 EXIF 를 걷은 바이트만 넣는다.
  사진 파일이 없으면 그 사진만 빼고, 다 없으면 표지가 그림인 게시물이 된다.
- 좋아요 · 댓글(답글 포함) · 댓글 좋아요 · 저장은 샘플 계정끼리만. 샘플이 아닌 사람의 행은 고치지 않는다.
- remove() 는 샘플 계정과 그 게시물 · 댓글 · 좋아요(그 게시물에 다른 사람이 단 것 포함)를 모두 지운다.

두 번 돌려도 안전하다: 사람은 이메일, 게시물은 (글쓴이, 책 제목)으로 찾아 이미 있으면 건너뛰고,
댓글 · 좋아요 · 사진은 이번에 새로 만든 게시물에만 붙인다. 소개 한 줄은 덮어쓴다(upsert).
누가 무엇을 하는지는 게시물마다 정해진 씨앗으로 고르므로 언제 돌려도 같은 모양이 나온다.
"""

from __future__ import annotations

import datetime as dt
import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import showcase_data as data

BOOK_SOURCE = "sample"  # 게시물 책 스냅샷의 출처 — 외부 id 는 showcase_data 의 책 키
AVATAR_SIDE = 256

AvatarMaker = Callable[[data.Reader], bytes | None]


# ── 앱에 싣는 그림 ──────────────────────────────────────────────────────────────────────────


ASSETS = Path(__file__).resolve().parent.parent / "data" / "showcase"
PHOTO_DIR = ASSETS / "photos"
AVATAR_DIR = ASSETS / "avatars"


def bundled_avatar(reader: data.Reader) -> bytes | None:
    """미리 그려 둔 256px 파스텔 그림(얼굴 · 글자 없음). 없으면 None — 이름 첫 글자로 보인다."""
    try:
        return (AVATAR_DIR / f"{reader.slug}.jpg").read_bytes()
    except FileNotFoundError:
        return None


# ── 좋아요 · 댓글 계획(순수 함수 — DB 없이 정해진다) ─────────────────────────────────────────


@dataclass
class CommentPlan:
    who: str
    body: str
    at: dt.datetime
    likers: list[str] = field(default_factory=list)
    replies: list[CommentPlan] = field(default_factory=list)


@dataclass
class Engagement:
    likes: list[tuple[str, dt.datetime]]
    comments: list[CommentPlan]
    saves: list[tuple[str, dt.datetime]]


NICK = {r.slug: r.nickname for r in data.READERS}


def _between(rng: random.Random, start: dt.datetime, end: dt.datetime, lo: float = 0.05) -> dt.datetime:
    """start 와 end 사이의 한 시각(앞쪽 lo 만큼은 비운다)."""
    return start + (end - start) * rng.uniform(lo, 0.97)


def plan_engagement(post: data.Post, created: dt.datetime, now: dt.datetime) -> Engagement:
    """한 게시물에 붙을 좋아요 · 댓글 · 답글 · 댓글 좋아요 · 저장.

    인기 글(hot)일수록 많고, 갓 올린 글은 적다.
    """
    rng = random.Random(f"engage/{post.who}/{post.book}")
    others = [r.slug for r in data.READERS if r.slug != post.who]
    if post.hot:
        n_likes, n_comments = rng.randint(7, 11), rng.randint(3, 5)
    else:
        n_likes = rng.randint(1, 6) if post.photos else rng.randint(0, 4)
        n_comments = rng.choice((0, 1, 1, 2, 2, 3))
    if post.hours < 1:
        n_likes, n_comments = min(n_likes, 2), min(n_comments, 1)
    elif post.hours < 6:
        n_likes, n_comments = min(n_likes, 5), min(n_comments, 2)

    likes = [(who, _between(rng, created, now)) for who in rng.sample(others, n_likes)]

    reading = post.status == "reading"
    pool = list(data.COMMENTS_READING if reading else data.COMMENTS_DONE)
    pool += data.COMMENTS_BOOK.get(post.book, [])
    for scene in post.photos:
        pool += data.COMMENTS_SCENE[scene]
    bodies = rng.sample(pool, n_comments)
    times = sorted(_between(rng, created, now) for _ in range(n_comments))
    comments = []
    for who, body, at in zip(rng.sample(others, n_comments), bodies, times, strict=True):
        likers = [x for x in rng.sample(others, rng.choice((0, 0, 1, 1, 2, 3))) if x != who]
        if rng.random() < 0.5:  # 글쓴이가 댓글에 하트
            likers.append(post.who)
        comments.append(CommentPlan(who, body, at, likers))
    if comments and (post.hot or rng.random() < 0.5):  # 글쓴이의 답글(인스타처럼 @이름)
        first = comments[0]
        reply = rng.choice(data.REPLIES_READING if reading else data.REPLIES)
        first.replies.append(
            CommentPlan(
                post.who, f"@{NICK[first.who]} {reply}", _between(rng, first.at, now, 0.1), [first.who]
            )
        )
        if post.hot and len(comments) >= 3:  # 다른 독자도 한마디
            third = comments[2].who
            first.replies.append(
                CommentPlan(
                    third, f"@{NICK[first.who]} 저도요!", _between(rng, first.replies[0].at, now, 0.1)
                )
            )
    n_saves = rng.randint(1, 3) if post.hot else int(rng.random() < 0.12)
    saves = [(who, _between(rng, created, now)) for who in rng.sample(others, n_saves)]
    return Engagement(likes, comments, saves)


# ── 심기 ─────────────────────────────────────────────────────────────────────────────────────


@dataclass
class Summary:
    users_created: int = 0
    users_existing: int = 0
    avatars: int = 0
    bios: int = 0
    posts_created: int = 0
    posts_skipped: int = 0
    photos: int = 0
    photos_missing: list[str] = field(default_factory=list)
    comments: int = 0
    comment_likes: int = 0
    likes: int = 0
    saves: int = 0
    stopped: bool = False  # 시간이 다 돼 멈췄다 — 다시 부르면 남은 게시물부터 이어 간다

    def __str__(self) -> str:
        lines = [
            f"샘플 독자: 새로 {self.users_created} · 이미 있음 {self.users_existing}"
            f" (프로필 사진 {self.avatars} · 소개 {self.bios})",
            f"게시물: 새로 {self.posts_created} · 건너뜀 {self.posts_skipped} · 사진 {self.photos}장",
            f"댓글 {self.comments}(답글 포함) · 댓글 좋아요 {self.comment_likes}"
            f" · 좋아요 {self.likes} · 저장 {self.saves}",
        ]
        if self.photos_missing:
            lines.append(
                f"없는 사진 {len(self.photos_missing)}장(그 사진만 빼고 올렸어요): "
                + ", ".join(self.photos_missing[:8])
                + (" …" if len(self.photos_missing) > 8 else "")
            )
        return "\n".join(lines)


def load_photos(folder: Path, post: data.Post, summary: Summary) -> list:
    """게시물 사진 — 서버와 같은 검사(check_upload)를 거친 바이트. 없거나 깨진 파일은 빼고 센다."""
    from app.services import post_photos as pp

    out = []
    for scene in post.photos:
        name = data.photo_name(post.book, scene)
        path = folder / name
        try:
            out.append(pp.check_upload(path.read_bytes()))
        except (FileNotFoundError, pp.PhotoError):
            summary.photos_missing.append(name)
    return out


async def seed(
    session: AsyncSession,
    photo_dir: Path = PHOTO_DIR,
    *,
    dry_run: bool = False,
    make_avatar: AvatarMaker = bundled_avatar,
    now: dt.datetime | None = None,
    budget_s: float | None = None,
) -> Summary:
    """샘플 독자 · 게시물을 심는다. dry_run 이면 읽기만 하고 아무것도 쓰지 않는다.

    budget_s 를 주면 그 시간이 지난 뒤로는 새 게시물을 시작하지 않고 멈춘다(summary.stopped) —
    서버리스 요청 시간 제한(Vercel 60초) 안에서 끝내려고. 게시물마다 저장하므로 다시 부르면 이어 간다."""
    deadline = time.monotonic() + budget_s if budget_s else None
    from app.models import User
    from app.models_posts import (
        PostComment,
        PostCommentLike,
        PostLike,
        PostPhoto,
        PostSave,
        ProfileBio,
        ReadingPost,
    )
    from app.services import sample
    from app.services.posts import KST, MAX_BIO, MAX_CAPTION, MAX_QUOTE

    now = now or dt.datetime.now(dt.UTC)
    summary = Summary()

    # 1. 사람 — 이메일로 찾는다(샘플 도메인만)
    emails = {sample.email_for(r.slug): r for r in data.READERS}
    found = {u.email: u for u in await session.scalars(select(User).where(User.email.in_(list(emails))))}
    users: dict[str, User] = {}
    for i, (email, reader) in enumerate(emails.items()):
        assert sample.is_sample_email(email) and len(reader.bio) <= MAX_BIO, reader
        user = found.get(email)
        if user is not None:
            summary.users_existing += 1
            if not dry_run:
                user.password_hash = None  # 샘플은 로그인할 수 없다
                if not user.avatar:
                    user.avatar = make_avatar(reader)
                    summary.avatars += 1
        else:
            summary.users_created += 1
            summary.avatars += 1
            if not dry_run:
                user = User(
                    nickname=reader.nickname,
                    email=email,
                    password_hash=None,
                    avatar=make_avatar(reader),
                    created_at=now - dt.timedelta(days=24 + i * 1.7),
                )
                session.add(user)
        if user is not None:
            users[reader.slug] = user
    if not dry_run:
        await session.flush()

    # 2. 소개 한 줄 — 덮어쓴다
    ids = {slug: u.id for slug, u in users.items()}
    bios = {
        b.user_id: b
        for b in await session.scalars(select(ProfileBio).where(ProfileBio.user_id.in_(list(ids.values()))))
    }
    for reader in data.READERS:
        uid = ids.get(reader.slug)
        bio = bios.get(uid) if uid else None
        if bio is not None and bio.bio == reader.bio:
            continue
        summary.bios += 1
        if dry_run:
            continue
        if bio is None:
            session.add(ProfileBio(user_id=uid, bio=reader.bio, updated_at=now))
        else:
            bio.bio, bio.updated_at = reader.bio, now

    # 3. 게시물 — (글쓴이, 책 제목)이 이미 있으면(지운 것 포함) 건너뛴다
    existing = set(
        (
            await session.execute(
                select(ReadingPost.author_id, ReadingPost.book_title).where(
                    ReadingPost.author_id.in_(list(ids.values()))
                )
            )
        ).all()
    )
    seen_keys: set[tuple[str, str]] = set()
    for post in data.POSTS:
        if deadline is not None and time.monotonic() > deadline:
            summary.stopped = True
            break
        b = data.BOOKS[post.book]
        assert (post.who, post.book) not in seen_keys, ("한 사람이 한 책에 게시물 하나", post)
        seen_keys.add((post.who, post.book))
        quote = b.quote if post.quote else None
        assert len(post.caption) <= MAX_CAPTION and (quote is None or len(quote) <= MAX_QUOTE), post
        assert post.status in ("done", "reading") and (post.rating is None) == (post.status == "reading"), (
            post
        )
        assert "page" not in post.photos or quote, ("필사 사진에는 문장이 있어야 한다", post)
        uid = ids.get(post.who)
        if uid is not None and (uid, b.title) in existing:
            summary.posts_skipped += 1
            continue
        photos = load_photos(photo_dir, post, summary)
        created = now - dt.timedelta(hours=post.hours)
        plan = plan_engagement(post, created, now)
        summary.posts_created += 1
        summary.photos += len(photos)
        summary.likes += len(plan.likes)
        summary.saves += len(plan.saves)
        summary.comments += sum(1 + len(c.replies) for c in plan.comments)
        summary.comment_likes += sum(
            len(c.likers) + sum(len(r.likers) for r in c.replies) for c in plan.comments
        )
        if dry_run:
            continue
        row = ReadingPost(
            author_id=uid,
            book_source=BOOK_SOURCE,
            external_id=post.book,
            book_title=b.title,
            book_author=b.author,
            cover_url=b.cover,
            status=post.status,
            rating=post.rating,
            caption=post.caption,
            quote=quote,
            visibility="all",
            post_day=created.astimezone(KST).date().isoformat(),
            created_at=created,
        )
        session.add(row)
        await session.flush()
        for idx, ph in enumerate(photos):
            session.add(
                PostPhoto(
                    post_id=row.id,
                    idx=idx,
                    data=ph.data,
                    width=ph.width,
                    height=ph.height,
                    digest=ph.digest,
                    created_at=created,
                )
            )
        for who, at in plan.likes:
            session.add(PostLike(post_id=row.id, user_id=ids[who], created_at=at))
        for who, at in plan.saves:
            session.add(PostSave(post_id=row.id, user_id=ids[who], created_at=at))
        for c in plan.comments:
            top = PostComment(post_id=row.id, user_id=ids[c.who], body=c.body, created_at=c.at)
            session.add(top)
            await session.flush()
            for r in c.replies:
                reply = PostComment(
                    post_id=row.id, user_id=ids[r.who], body=r.body, parent_id=top.id, created_at=r.at
                )
                session.add(reply)
                await session.flush()
                for who in r.likers:
                    session.add(PostCommentLike(comment_id=reply.id, user_id=ids[who], created_at=r.at))
            for who in c.likers:
                session.add(PostCommentLike(comment_id=top.id, user_id=ids[who], created_at=c.at))
        await session.commit()  # 게시물마다 저장 — 시간이 다 돼 멈춰도 여기까지는 남고, 다시 부르면 이어 간다
    if not dry_run:
        await session.commit()
    return summary


async def status(session: AsyncSession) -> tuple[int, int]:
    """(샘플 계정 수, 지워지지 않은 샘플 게시물 수) — 관리자 화면에 보인다."""
    from app.models import User
    from app.models_posts import ReadingPost
    from app.services import sample

    users = await session.scalar(select(func.count()).select_from(User).where(sample.cond(User.email)))
    posts = await session.scalar(
        select(func.count())
        .select_from(ReadingPost)
        .join(User, User.id == ReadingPost.author_id)
        .where(sample.cond(User.email), ReadingPost.deleted_at.is_(None))
    )
    return users or 0, posts or 0


async def remove(session: AsyncSession) -> tuple[int, int]:
    """샘플 계정과 그 흔적을 모두 지운다 — (지운 계정 수, 지운 게시물 수).

    Postgres 는 FK CASCADE 로도 지워지지만, 어느 DB 에서든 같게 자식 행부터 직접 지운다.
    샘플 게시물에 진짜 사용자가 단 좋아요 · 댓글 · 저장 · 신고도 게시물과 함께 사라진다."""
    from app.models import User
    from app.models_posts import (
        PostComment,
        PostCommentLike,
        PostCommentReport,
        PostLike,
        PostPhoto,
        PostReport,
        PostSave,
        ProfileBio,
        ReadingPost,
    )
    from app.services import sample

    uids = list(await session.scalars(select(User.id).where(sample.cond(User.email))))
    if not uids:
        return 0, 0
    pids = list(await session.scalars(select(ReadingPost.id).where(ReadingPost.author_id.in_(uids))))
    cids = select(PostComment.id).where(or_(PostComment.post_id.in_(pids), PostComment.user_id.in_(uids)))
    await session.execute(
        delete(PostCommentLike).where(
            or_(PostCommentLike.comment_id.in_(cids), PostCommentLike.user_id.in_(uids))
        )
    )
    await session.execute(
        delete(PostCommentReport).where(
            or_(PostCommentReport.comment_id.in_(cids), PostCommentReport.reporter_id.in_(uids))
        )
    )
    # 답글 먼저(부모를 가리키는 FK), 그다음 나머지 댓글
    await session.execute(
        delete(PostComment).where(PostComment.id.in_(cids), PostComment.parent_id.is_not(None))
    )
    await session.execute(delete(PostComment).where(PostComment.id.in_(cids)))
    for model, col in ((PostLike, "user_id"), (PostSave, "user_id"), (PostReport, "reporter_id")):
        await session.execute(
            delete(model).where(or_(model.post_id.in_(pids), getattr(model, col).in_(uids)))
        )
    await session.execute(delete(PostPhoto).where(PostPhoto.post_id.in_(pids)))
    await session.execute(delete(ReadingPost).where(ReadingPost.id.in_(pids)))
    await session.execute(delete(ProfileBio).where(ProfileBio.user_id.in_(uids)))
    await session.execute(delete(User).where(User.id.in_(uids)))
    await session.commit()
    return len(uids), len(pids)
