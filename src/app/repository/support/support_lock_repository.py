"""수집이 동시에 두 번 실행되지 않도록 막는 PostgreSQL advisory lock."""
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgresql import engine

LOCK_KEYS = {"group": 20261208, "id": 1}  # 지원 정책 수집 전용 잠금 번호


# 잠금을 시도하고 성공 여부를 알려준다. 블록이 끝나면 잠금을 푼다.
@asynccontextmanager
async def support_sync_lock():
    # 잠금은 DB 연결에 묶이므로, 수집이 끝날 때까지 전용 연결 하나를 붙잡는다.
    async with engine.connect() as connection:
        locked = await connection.scalar(text("SELECT pg_try_advisory_lock(:group, :id)"), LOCK_KEYS)
        await connection.commit()
        try:
            yield locked
        finally:
            if locked:
                await connection.execute(text("SELECT pg_advisory_unlock(:group, :id)"), LOCK_KEYS)
                await connection.commit()


# 지금 누군가 수집 잠금을 잡고 있는지 확인한다.
async def is_support_sync_running(db: AsyncSession) -> bool:
    return await db.scalar(text(
        "SELECT EXISTS (SELECT 1 FROM pg_locks WHERE locktype = 'advisory' AND granted"
        " AND classid = :group AND objid = :id AND objsubid = 2"
        " AND database = (SELECT oid FROM pg_database WHERE datname = current_database()))"
    ), LOCK_KEYS)
