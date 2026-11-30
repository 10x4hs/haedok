"""샘플 독자 · 게시물을 로컬 DB 에 심는다(실제 서버는 관리자 화면의 '샘플 넣기' 버튼 — app/admin.py).

    python scripts/seed_showcase.py "$DATABASE_URL"                 # 심기(앱에 실린 사진 · 프로필 사진 사용)
    python scripts/seed_showcase.py "$DATABASE_URL" --dry-run       # 할 일만 출력
    python scripts/seed_showcase.py "$DATABASE_URL" --remove        # 샘플 계정과 그 흔적 지우기
    uv run --extra scripts python scripts/seed_showcase.py --avatars # 프로필 사진 12장 다시 그리기(Pillow)

심는 규칙은 app/services/showcase.py, 내용은 app/services/showcase_data.py,
사진은 scripts/showcase_photos.py 가 app/data/showcase/photos 에 그린다.
"""

import argparse
import asyncio
import colorsys
import io
import random
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

from app.services import showcase  # noqa: E402
from app.services import showcase_data as data  # noqa: E402

AVATAR_SIDE = 256


def _pastel(hue: float, light: float = 0.8, sat: float = 0.5) -> tuple[int, int, int]:
    r, g, b = colorsys.hls_to_rgb((hue % 360) / 360, light, sat)
    return int(r * 255), int(g * 255), int(b * 255)


def avatar_jpeg(reader: data.Reader) -> bytes:
    """256px 파스텔 그림 — 두 색 대각선 그라데이션 위에 흐린 동그라미 서넛. 얼굴 · 글자 없음."""
    from PIL import Image, ImageDraw, ImageFilter

    rng = random.Random(f"avatar/{reader.slug}")
    s = AVATAR_SIDE
    # 세로 그라데이션을 크게 만들어 돌린 뒤 가운데만 잘라 쓴다(모서리가 비지 않게)
    mask = Image.linear_gradient("L").resize((s * 2, s * 2)).rotate(rng.choice((35, 125, 215, 305)))
    mask = mask.crop((s // 2, s // 2, s // 2 + s, s // 2 + s))
    a = Image.new("RGB", (s, s), _pastel(reader.hue, 0.82, 0.55))
    b = Image.new("RGB", (s, s), _pastel(reader.hue + rng.randint(35, 80), 0.72, 0.45))
    img = Image.composite(a, b, mask).convert("RGBA")
    for _ in range(rng.randint(3, 4)):
        r = rng.randint(38, 96)
        x, y = rng.randint(0, s), rng.randint(0, s)
        col = _pastel(reader.hue + rng.choice((-50, 30, 160, 200)), rng.uniform(0.7, 0.9), 0.55)
        # 투명한 바탕도 같은 색으로 깔아야 흐리게 할 때 가장자리에 검은 테가 생기지 않는다
        blob = Image.new("RGBA", (s, s), (*col, 0))
        ImageDraw.Draw(blob).ellipse((x - r, y - r, x + r, y + r), fill=(*col, rng.randint(120, 190)))
        img.alpha_composite(blob.filter(ImageFilter.GaussianBlur(14)))
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=86, optimize=True)
    return out.getvalue()


def write_avatars(folder: Path = showcase.AVATAR_DIR) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for reader in data.READERS:
        (folder / f"{reader.slug}.jpg").write_bytes(avatar_jpeg(reader))
    print(f"프로필 사진 {len(data.READERS)}장 → {folder}")


def engine_url(raw: str) -> str:
    """앱과 같은 규칙으로 주소를 고친다(postgres://…?sslmode= → postgresql+asyncpg://…?ssl=)."""
    from app.core.config import Settings

    return Settings(database_url=raw).database_url


def describe(url: str) -> str:
    """출력용 — 비밀번호를 뺀 '드라이버 · 호스트 · DB 이름'."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname or ''}{parts.path}"


async def main(
    db_url: str, *, dry_run: bool = False, remove: bool = False, photo_dir: Path = showcase.PHOTO_DIR
):
    if not db_url.strip():
        raise SystemExit("DATABASE_URL 이 비어 있어요 — 심을 DB 주소를 넣어 주세요")
    url = engine_url(db_url.strip())
    connect_args = (
        {"statement_cache_size": 0} if url.startswith("postgresql+asyncpg") and "-pooler" in url else {}
    )
    engine = create_async_engine(url, connect_args=connect_args)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            if remove:
                users, posts = await showcase.remove(session)
                return f"샘플 계정 {users}개와 게시물 {posts}개를 지웠어요"
            return await showcase.seed(session, photo_dir, dry_run=dry_run)
    finally:
        await engine.dispose()


def cli(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="샘플 독자 · 게시물 심기(두 번 돌려도 안전)")
    ap.add_argument("database_url", nargs="?", default="", help='DB 주소 — 보통 "$DATABASE_URL"')
    ap.add_argument("--dry-run", action="store_true", help="무엇을 할지만 출력하고 아무것도 쓰지 않는다")
    ap.add_argument("--remove", action="store_true", help="샘플 계정과 그 게시물 · 댓글 · 좋아요를 지운다")
    ap.add_argument("--photos", type=Path, default=showcase.PHOTO_DIR, help="사진 폴더(기본: 앱에 실린 것)")
    ap.add_argument("--avatars", action="store_true", help="프로필 사진 12장을 다시 그린다(Pillow 필요)")
    args = ap.parse_args(argv)
    if args.avatars:
        write_avatars()
        return
    if not args.database_url.strip():
        raise SystemExit("DATABASE_URL 이 비어 있어요 — 심을 DB 주소를 넣어 주세요")
    print(("[미리 보기] " if args.dry_run else "") + "대상:", describe(engine_url(args.database_url.strip())))
    print(
        asyncio.run(main(args.database_url, dry_run=args.dry_run, remove=args.remove, photo_dir=args.photos))
    )
    if args.dry_run:
        print("[미리 보기] 아무것도 쓰지 않았어요")


if __name__ == "__main__":
    cli()
