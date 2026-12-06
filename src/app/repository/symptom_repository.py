from datetime import datetime

from fastapi import Depends
from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgresql import get_postgresql_db
from app.model.pregnancy_model import Pregnancy
from app.repository.pregnancy_access import readable_pregnancy_query
from app.model.pregnancy_record_model import PregnancyRecord
from app.model.pregnancy_symptom_model import PregnancySymptom


# 증상 기록(pregnancy_records / pregnancy_symptoms) DB 접근 계층
class SymptomRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    # 본인 소유의 임신 정보 조회
    async def find_owned_pregnancy(self, pregnancy_id: int, user_id: int) -> Pregnancy | None:
        return await self.db.scalar(select(Pregnancy).where(
            Pregnancy.id == pregnancy_id, Pregnancy.user_id == user_id,
        ))

    # 조회 가능한 임신 정보: 본인 또는 승인된 보호자 (보호자는 읽기 전용)
    async def find_readable_pregnancy(self, pregnancy_id: int, user_id: int) -> Pregnancy | None:
        return await self.db.scalar(readable_pregnancy_query(pregnancy_id, user_id))

    # 기간 [start, end) 의 증상 기록 한 건 조회 (하루 한 건 정책, 중복이 있으면 가장 최근 것)
    async def find_record_between(self, pregnancy_id: int, start: datetime, end: datetime) -> PregnancyRecord | None:
        return await self.db.scalar(
            select(PregnancyRecord)
            .where(
                PregnancyRecord.pregnancy_id == pregnancy_id,
                PregnancyRecord.preg_record_date >= start, PregnancyRecord.preg_record_date < end,
            )
            .order_by(PregnancyRecord.id.desc())
            .limit(1)
        )

    # 목록 조회 공통 조건: 임신 정보 + 시작 시각 이후 + (선택한 증상 중 하나라도 가진 기록)
    @staticmethod
    def _list_conditions(pregnancy_id: int, start: datetime | None, symptom_types: list[str]):
        conditions = [PregnancyRecord.pregnancy_id == pregnancy_id]
        if start is not None:
            conditions.append(PregnancyRecord.preg_record_date >= start)
        if symptom_types:
            conditions.append(exists().where(
                PregnancySymptom.pregnancy_record_id == PregnancyRecord.id,
                PregnancySymptom.preg_symptoms_type.in_(symptom_types),
            ))
        return conditions

    # 증상 목록 한 페이지 (최신순)
    async def find_records_page(self, pregnancy_id: int, start: datetime | None, symptom_types: list[str],
                                offset: int, limit: int) -> list[PregnancyRecord]:
        result = await self.db.scalars(
            select(PregnancyRecord)
            .where(*self._list_conditions(pregnancy_id, start, symptom_types))
            .order_by(PregnancyRecord.preg_record_date.desc(), PregnancyRecord.id.desc())
            .offset(offset).limit(limit)
        )
        return list(result)

    # 증상 목록 전체 개수
    async def count_records(self, pregnancy_id: int, start: datetime | None, symptom_types: list[str]) -> int:
        return await self.db.scalar(
            select(func.count()).select_from(PregnancyRecord)
            .where(*self._list_conditions(pregnancy_id, start, symptom_types))
        ) or 0

    # 기간 [start, end) 의 증상 기록 전체 (오래된 순) - 월 요약, 주간 컨디션에 사용
    async def find_records_between(self, pregnancy_id: int, start: datetime, end: datetime) -> list[PregnancyRecord]:
        result = await self.db.scalars(
            select(PregnancyRecord)
            .where(
                PregnancyRecord.pregnancy_id == pregnancy_id,
                PregnancyRecord.preg_record_date >= start, PregnancyRecord.preg_record_date < end,
            )
            .order_by(PregnancyRecord.preg_record_date, PregnancyRecord.id)
        )
        return list(result)

    # 증상 기록 한 건 조회 (임신 정보 범위 안에서만)
    async def find_record(self, pregnancy_id: int, record_id: int) -> PregnancyRecord | None:
        return await self.db.scalar(select(PregnancyRecord).where(
            PregnancyRecord.id == record_id, PregnancyRecord.pregnancy_id == pregnancy_id,
        ))

    # 기준 시각 바로 이전(previous=True) 또는 이후(previous=False)의 기록 한 건
    async def find_neighbor_record(self, pregnancy_id: int, boundary: datetime, previous: bool) -> PregnancyRecord | None:
        query = select(PregnancyRecord).where(PregnancyRecord.pregnancy_id == pregnancy_id)
        if previous:
            query = query.where(PregnancyRecord.preg_record_date < boundary).order_by(
                PregnancyRecord.preg_record_date.desc(), PregnancyRecord.id.desc())
        else:
            query = query.where(PregnancyRecord.preg_record_date >= boundary).order_by(
                PregnancyRecord.preg_record_date, PregnancyRecord.id)
        return await self.db.scalar(query.limit(1))

    # 증상 기록 삭제 (딸린 증상 종류는 먼저 지운다)
    async def delete_record(self, record: PregnancyRecord) -> None:
        await self.replace_symptoms(record.id, [])
        await self.db.delete(record)
        await self.db.flush()

    # 기준 시각 이전의 최근 증상 기록을 최신순으로 조회
    async def find_recent_records_before(self, pregnancy_id: int, before: datetime, limit: int) -> list[PregnancyRecord]:
        result = await self.db.scalars(
            select(PregnancyRecord)
            .where(PregnancyRecord.pregnancy_id == pregnancy_id, PregnancyRecord.preg_record_date < before)
            .order_by(PregnancyRecord.preg_record_date.desc(), PregnancyRecord.id.desc())
            .limit(limit)
        )
        return list(result)

    # 증상 기록들에 딸린 증상 종류 조회: {기록 id: [증상 종류, ...]}
    async def find_symptom_types(self, record_ids: list[int]) -> dict[int, list[str]]:
        if not record_ids:
            return {}
        rows = await self.db.execute(
            select(PregnancySymptom.pregnancy_record_id, PregnancySymptom.preg_symptoms_type)
            .where(PregnancySymptom.pregnancy_record_id.in_(record_ids))
            .order_by(PregnancySymptom.id)
        )
        symptoms: dict[int, list[str]] = {}
        for record_id, symptom_type in rows:
            symptoms.setdefault(record_id, []).append(symptom_type)
        return symptoms

    # 증상 기록 추가 (저장은 save에서 한 번에)
    async def add_record(self, **values) -> PregnancyRecord:
        record = PregnancyRecord(**values)
        self.db.add(record)
        await self.db.flush()
        return record

    # 증상 기록 수정 (저장은 save에서 한 번에)
    async def update_record(self, record: PregnancyRecord, **values) -> PregnancyRecord:
        for key, value in values.items():
            setattr(record, key, value)
        await self.db.flush()
        return record

    # 기록에 딸린 증상 종류를 전달된 목록으로 통째로 교체
    async def replace_symptoms(self, record_id: int, symptom_types: list[str]) -> None:
        existing = await self.db.scalars(
            select(PregnancySymptom).where(PregnancySymptom.pregnancy_record_id == record_id)
        )
        for symptom in existing:
            await self.db.delete(symptom)
        await self.db.flush()
        for symptom_type in symptom_types:
            self.db.add(PregnancySymptom(pregnancy_record_id=record_id, preg_symptoms_type=symptom_type))
        await self.db.flush()

    async def save(self) -> None:
        await self.db.commit()


def get_symptom_repository(db: AsyncSession = Depends(get_postgresql_db)):
    return SymptomRepository(db)
