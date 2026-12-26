"""신고(reports) · 대결방 내보내기(room_bans) 마이그레이션.

올리고 → 내리고 → 다시 올려도 되고, 올린 결과가 모델과 어긋나지 않는다(CI 의 alembic check 와 같은 비교).
"""

import importlib.util
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import StaticPool

from app.db.base import Base

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations" / "versions"
REVISION = "846c7ad2ab03"
NEW = {"reports", "room_bans"}


def _migration():
    files = sorted(MIGRATIONS.glob(f"{REVISION}_*.py"))
    assert len(files) == 1, files
    spec = importlib.util.spec_from_file_location("safety_migration", files[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _table_of(diff) -> str | None:
    """compare_metadata 결과 한 줄이 어느 테이블 이야기인지."""
    if isinstance(diff, list):  # 칼럼 수정은 [("modify_type", schema, table, column, ...)] 묶음
        return diff[0][2]
    kind, *rest = diff
    if kind in ("add_table", "remove_table"):
        return rest[0].name
    if kind in ("add_column", "remove_column"):
        return rest[1]
    if kind in ("add_index", "remove_index", "add_constraint", "remove_constraint"):
        return rest[0].table.name
    if kind in ("add_fk", "remove_fk"):
        return rest[0].parent.name
    return None


def test_revision_follows_current_head():
    mod = _migration()
    assert mod.revision == REVISION and mod.down_revision == "b99f8a3c5d09"
    others = [p for p in MIGRATIONS.glob("*.py") if not p.name.startswith(REVISION)]
    assert not any(f"'{REVISION}'" in p.read_text() for p in others)  # 갈래가 생기지 않는다


async def test_upgrade_downgrade_upgrade_matches_models():
    mod = _migration()
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)

    def run(sync_conn, step) -> set[str]:
        with Operations.context(MigrationContext.configure(sync_conn)):
            step()
        return set(inspect(sync_conn).get_table_names())

    def drift(sync_conn) -> list:
        diffs = compare_metadata(MigrationContext.configure(sync_conn), Base.metadata)
        return [d for d in diffs if _table_of(d) in NEW]

    async with engine.begin() as conn:
        before = [t for name, t in Base.metadata.tables.items() if name not in NEW]
        await conn.run_sync(lambda c: Base.metadata.create_all(c, tables=before))
        assert NEW <= await conn.run_sync(run, mod.upgrade)
        assert await conn.run_sync(drift) == []
        assert not NEW & await conn.run_sync(run, mod.downgrade)
        assert NEW <= await conn.run_sync(run, mod.upgrade)
        assert await conn.run_sync(drift) == []
    await engine.dispose()
