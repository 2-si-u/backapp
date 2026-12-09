from fastapi import Depends
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.enum.hospital_enum import HospitalTypeEnum
from app.infrastructure.postgresql import get_postgresql_db
from app.model.hospital_model import Hospital
from app.model.hospital_directory_model import HospitalDirectory
from app.model.doctor_model import Doctor


def nestep_hospitals_query():
    approved_doctor = select(Doctor.id).where(
        Doctor.hospital_directory_id == HospitalDirectory.id,
        Doctor.doctor_status.is_(True), Doctor.doctor_deleted_at.is_(None),
        Doctor.doctor_verification_status.is_(True), Doctor.doctor_review_status == "APPROVED",
    ).exists()
    # EXISTS이므로 같은 기관에 가입 의사가 여러 명이어도 기관은 한 번만 반환합니다.
    return select(HospitalDirectory).where(
        approved_doctor, HospitalDirectory.is_active.is_(True),
        HospitalDirectory.hospital_latitude.between(32, 39),
        HospitalDirectory.hospital_longitude.between(124, 132),
    ).order_by(HospitalDirectory.hospital_name, HospitalDirectory.id)


class HospitalRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def search_active_directory(self, query: str):
        query = query.strip()
        if not query:
            return []

        escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        statement = select(
            Hospital.id, Hospital.hospital_name, Hospital.hospital_address, Hospital.obgyn_specialist_count,
        ).where(
            Hospital.is_active.is_(True),
            or_(Hospital.hospital_name.ilike(pattern, escape="\\"), Hospital.hospital_address.ilike(pattern, escape="\\")),
        ).order_by(Hospital.hospital_name, Hospital.hospital_address, Hospital.id).limit(30)
        return (await self.db.execute(statement)).all()

    async def get_hospitals(self, hospital_type: HospitalTypeEnum | None = None) -> list[Hospital]:
        # 현재 규모에서는 목록 전체를 전달하고 지도 범위 필터는 프론트에서 처리합니다.
        statement = select(Hospital).where(Hospital.from_delivery_list.is_(True), Hospital.is_active.is_(True)).order_by(Hospital.id)
        if hospital_type is not None:
            statement = statement.where(Hospital.hospital_type == hospital_type)

        result = await self.db.execute(statement)
        return list(result.scalars().all())

    async def get_nestep_hospitals(self) -> list[HospitalDirectory]:
        result = await self.db.scalars(nestep_hospitals_query())
        return list(result.all())


def get_hospital_repository(db: AsyncSession = Depends(get_postgresql_db)):
    return HospitalRepository(db)
