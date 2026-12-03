from datetime import datetime

from fastapi import Depends
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgresql import get_postgresql_db
from app.model.pregnancy_model import Pregnancy
from app.repository.pregnancy_home_repository import schedule_query


# 메인 페이지에 필요한 조회만 담당한다. (데이터를 바꾸지 않는다)
class MainRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    # 본인의 진행 중(PREBIRTH)인 임신 중 가장 최근 것
    async def find_current_pregnancy(self, user_id: int) -> Pregnancy | None:
        return await self.db.scalar(
            select(Pregnancy)
            .where(Pregnancy.user_id == user_id, Pregnancy.pregnancy_status == "PREBIRTH")
            .order_by(Pregnancy.id.desc())
            .limit(1)
        )

    # 기간 [start, end) 의 일정 건수 (산모 캘린더 + 취소되지 않은 병원 예약)
    async def count_schedules(self, pregnancy_id: int, start: datetime, end: datetime) -> int:
        schedules = schedule_query(pregnancy_id)
        return await self.db.scalar(
            select(func.count()).select_from(schedules)
            .where(schedules.c.scheduled_at >= start, schedules.c.scheduled_at < end)
        )

    # 기간 [start, end) 의 일정 중 limit 건. 다가오는 일정을 가까운 순으로 먼저 고르고, 남는 자리는 최근에 지난 일정으로 채운다.
    async def find_schedules(
        self, pregnancy_id: int, start: datetime, end: datetime, now: datetime, limit: int,
    ) -> list[dict]:
        schedules = schedule_query(pregnancy_id)
        is_past = case((schedules.c.scheduled_at < now, 1), else_=0)
        upcoming_time = case((schedules.c.scheduled_at >= now, schedules.c.scheduled_at))
        result = await self.db.execute(
            select(schedules)
            .where(schedules.c.scheduled_at >= start, schedules.c.scheduled_at < end)
            .order_by(is_past, upcoming_time, schedules.c.scheduled_at.desc(), schedules.c.source, schedules.c.id)
            .limit(limit)
        )
        return [dict(row) for row in result.mappings()]


# 레포지토리 주입 팩토리 함수
def get_main_repository(db: AsyncSession = Depends(get_postgresql_db)):
    return MainRepository(db)
