"""app/services/showcase.py(+ scripts/seed_showcase.py) — 샘플 독자 심기 · 지우기: 샘플 계정만 만들고, 두 번 돌려도 그대로다."""

import base64
import datetime as dt

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import models_posts  # noqa: F401  (게시물 테이블을 메타데이터에 올린다)
from app.db.base import Base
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
from app.services import sample, showcase, showcase_data
from scripts import seed_showcase

# 8×10 회색 JPEG(Pillow 로 한 번 만들어 둔 것) — 개발 환경에는 Pillow 가 없어서 바이트로 둔다
TINY_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAA0JCgsKCA0LCgsODg0PEyAVExISEyccHhcgLikxMC4pLSwzOko+MzZGNywtQFdBRkxOUlNSMj5aYVpQYEpRUk//2wBDAQ4ODhMREyYVFSZPNS01T09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT0//wAARCAAKAAgDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDYooorgO0//9k="
)
# 사진 폴더에는 세 장만 — 나머지 사진은 없으니 그 게시물은 사진을 빼고(또는 표지만으로) 올라가야 한다
PHOTOS = ("the-stranger-train.jpg", "demian-library.jpg", "1984-desk.jpg")


def fake_avatar(reader) -> bytes:
    return TINY_JPEG


@pytest.fixture
async def db(tmp_path):
    """임시 SQLite 파일 — 앱 메타데이터로 표를 만들고, 샘플이 아닌 사람의 게시물 하나를 미리 둔다."""
    url = f"sqlite+aiosqlite:///{tmp_path / 'showcase.db'}"
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        real = User(nickname="진짜 독자", email="reader@example.com", password_hash="x" * 60)
        s.add(real)
        await s.flush()
        s.add(
            ReadingPost(
                author_id=real.id,
                book_source="store",
                external_id="1",
                book_title="데미안",
                status="done",
                rating=5,
                caption="",
                visibility="friends",
                post_day="2026-11-01",
            )
        )
        await s.commit()
    yield url, factory
    await engine.dispose()


@pytest.fixture
def photo_dir(tmp_path):
    d = tmp_path / "photos"
    d.mkdir()
    for name in PHOTOS:
        (d / name).write_bytes(TINY_JPEG)
    return d


async def run(url, photo_dir, **kw):
    engine = create_async_engine(url)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as s:
            return await showcase.seed(s, photo_dir, **kw)
    finally:
        await engine.dispose()


async def _count(factory, model, *where) -> int:
    async with factory() as s:
        return await s.scalar(select(func.count()).select_from(model).where(*where))


async def _counts(factory) -> dict[str, int]:
    return {
        m.__name__: await _count(factory, m)
        for m in (User, ReadingPost, PostPhoto, PostLike, PostComment, PostCommentLike, PostSave, ProfileBio)
    }


async def test_seed_twice_is_idempotent_and_only_sample(db, photo_dir):
    url, factory = db
    first = await run(url, photo_dir, make_avatar=fake_avatar)
    assert first.users_created == 12 and first.posts_created == len(showcase_data.POSTS)
    after_first = await _counts(factory)

    second = await run(url, photo_dir, make_avatar=fake_avatar)
    assert second.users_created == 0 and second.users_existing == 12
    assert second.posts_created == 0 and second.posts_skipped == len(showcase_data.POSTS)
    assert second.likes == second.comments == second.photos == second.bios == 0
    assert await _counts(factory) == after_first  # 두 번째에는 아무것도 늘지 않는다

    async with factory() as s:
        samples = list(await s.scalars(select(User).where(sample.cond(User.email))))
        assert len(samples) == 12
        assert len({u.nickname for u in samples}) == 12
        assert all(sample.is_sample_email(u.email) and u.password_hash is None and u.avatar for u in samples)
        sample_ids = {u.id for u in samples}

        posts = list(await s.scalars(select(ReadingPost).where(ReadingPost.author_id.in_(sample_ids))))
        assert 40 <= len(posts) <= 55
        assert {p.visibility for p in posts} == {"all"}
        assert len({(p.author_id, p.book_title) for p in posts}) == len(posts)
        now = dt.datetime.now(dt.UTC)
        recent = [p for p in posts if now - p.created_at.replace(tzinfo=dt.UTC) < dt.timedelta(hours=24)]
        assert len(recent) == 6

        # 사진은 폴더에 있던 세 장만 — 없는 사진은 빠지고 게시물은 그대로 올라간다
        assert await s.scalar(select(func.count()).select_from(PostPhoto)) == len(PHOTOS)
        # 좋아요 · 댓글 · 저장은 샘플끼리만, 진짜 독자의 행은 그대로
        for model, col in (
            (PostLike, PostLike.user_id),
            (PostComment, PostComment.user_id),
            (PostSave, PostSave.user_id),
        ):
            assert not (set(await s.scalars(select(col))) - sample_ids), model.__name__
        real = await s.scalar(select(User).where(User.email == "reader@example.com"))
        assert real.password_hash == "x" * 60
        real_post = await s.scalar(select(ReadingPost).where(ReadingPost.author_id == real.id))
        assert (
            await s.scalar(select(func.count()).select_from(PostLike).where(PostLike.post_id == real_post.id))
            == 0
        )
        # 답글은 한 단계, @이름으로 시작
        replies = list(await s.scalars(select(PostComment).where(PostComment.parent_id.is_not(None))))
        assert replies and all(r.body.startswith("@") for r in replies)


async def test_dry_run_writes_nothing(db, photo_dir):
    url, factory = db
    before = await _counts(factory)
    plan = await run(url, photo_dir, dry_run=True, make_avatar=fake_avatar)
    assert plan.users_created == 12 and plan.posts_created == len(showcase_data.POSTS)
    assert await _counts(factory) == before


def test_refuses_empty_database_url(photo_dir):
    with pytest.raises(SystemExit):
        seed_showcase.cli(["", "--dry-run"])


def test_content_rules():
    """내용 규칙: 사진은 쇼케이스 표지로만, 한 게시물 사진은 같은 비율, 필사 사진엔 문장, 다른 시드의 이름은 쓰지 않는다."""
    used = {"하린", "민준", "서연", "도윤", "유나", "지우"}
    assert not used & {r.nickname for r in showcase_data.READERS}
    assert all(len(r.bio) <= 150 for r in showcase_data.READERS)
    with_photos = [p for p in showcase_data.POSTS if p.photos]
    assert 0.55 <= len(with_photos) / len(showcase_data.POSTS) <= 0.75
    for p in with_photos:
        assert p.book in showcase_data.SHOWCASE
        assert len({showcase_data.SCENES[sc] for sc in p.photos}) == 1, p
        assert "page" not in p.photos or (p.quote and showcase_data.BOOKS[p.book].quote), p
    assert 35 <= len(showcase_data.photo_plan()) <= 45


def test_avatar_is_small_square_jpeg():
    pytest.importorskip("PIL")
    data = seed_showcase.avatar_jpeg(showcase_data.READERS[0])
    assert data.startswith(b"\xff\xd8") and len(data) < 60_000


def test_bundled_assets_cover_every_photo_and_reader():
    """실제 서버는 앱에 실린 그림만 쓴다 — 게시물이 부르는 사진 43장 · 프로필 사진 12장이 다 있고 앱 상한 안."""
    from app.services import post_photos

    names = {showcase_data.photo_name(p.book, sc) for p in showcase_data.POSTS for sc in p.photos}
    for name in names:
        post_photos.check_upload((showcase.PHOTO_DIR / name).read_bytes())  # 깨졌거나 크면 PhotoError
    for reader in showcase_data.READERS:
        assert showcase.bundled_avatar(reader).startswith(b"\xff\xd8"), reader.slug


async def test_remove_deletes_samples_and_their_traces_only(db, photo_dir):
    url, factory = db
    await run(url, photo_dir, make_avatar=fake_avatar)
    async with factory() as s:
        real = await s.scalar(select(User).where(User.email == "reader@example.com"))
        target = await s.scalar(select(ReadingPost).where(ReadingPost.author_id != real.id))
        s.add(PostLike(post_id=target.id, user_id=real.id))  # 진짜 사람이 샘플 글에 누른 좋아요
        s.add(PostComment(post_id=target.id, user_id=real.id, body="좋아요"))
        await s.commit()
    engine = create_async_engine(url)
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        assert await showcase.status(s) == (12, len(showcase_data.POSTS))
        assert await showcase.remove(s) == (12, len(showcase_data.POSTS))
        assert await showcase.status(s) == (0, 0)
        assert await showcase.remove(s) == (0, 0)
    await engine.dispose()
    left = await _counts(factory)
    assert left["User"] == 1 and left["ReadingPost"] == 1  # 진짜 독자와 그 글만
    assert left["PostLike"] == left["PostComment"] == left["PostCommentLike"] == left["PostPhoto"] == 0
    assert left["PostSave"] == left["ProfileBio"] == 0


async def test_time_budget_stops_early_and_the_next_run_resumes(db, photo_dir):
    url, factory = db
    first = await run(url, photo_dir, make_avatar=fake_avatar, budget_s=1e-9)
    assert first.stopped and first.posts_created == 0 and first.users_created == 12
    second = await run(url, photo_dir, make_avatar=fake_avatar)
    assert not second.stopped and second.posts_created == len(showcase_data.POSTS)
