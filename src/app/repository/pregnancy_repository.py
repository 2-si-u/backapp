from fastapi import Depends
from sqlalchemy import select, exists
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgresql import get_postgresql_db
from app.model.pregnancy_model import Pregnancy
from app.model.fetus_model import Fetus
from app.schema.pregnancy_schema import PregnancyCreateDTO


class PregnancyRepository:

    # 생성자 주입
    def __init__(self, db: AsyncSession):
        self.db = db

    # 0. 임신 중(PREBIRTH)인 임신 정보 존재 여부
    async def exists_prebirth_by_user_id(self, user_id: int) -> bool:
        query = select(exists().where(
            Pregnancy.user_id == user_id,
            Pregnancy.pregnancy_status == "PREBIRTH",
        ))
        result = await self.db.execute(query)
        return result.scalar()

    # 0-1. 임신 중(PREBIRTH)인 가장 최근 임신 정보 조회
    async def find_prebirth_by_user_id(self, user_id: int) -> Pregnancy | None:
        result = await self.db.execute(
            select(Pregnancy)
            .where(Pregnancy.user_id == user_id, Pregnancy.pregnancy_status == "PREBIRTH")
            .order_by(Pregnancy.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    # 1. 임신 정보 + 태아 정보 생성 (한 트랜잭션)
    async def create_pregnancy_with_fetuses(self, user_id: int, dto: PregnancyCreateDTO) -> Pregnancy:
        pregnancy = Pregnancy(
            user_id=user_id,
            pregnancy_previous_birth=dto.pregnancy_previous_birth,
            pregnancy_gestational_weeks=dto.pregnancy_gestational_weeks,
            pregnancy_gestational_reference=dto.pregnancy_gestational_reference,
            pregnancy_due_date=dto.pregnancy_due_date,
            pregnancy_premature_birth=dto.pregnancy_premature_birth,
            pregnancy_miscarriage=dto.pregnancy_miscarriage,
            pregnancy_status="PREBIRTH",
        )
        self.db.add(pregnancy)
        await self.db.flush()  # pregnancy.id 확보

        # 관계 컬렉션(lazy load)을 건드리지 않도록 FK로 직접 생성
        self.db.add_all([
            Fetus(
                pregnancy_id=pregnancy.id,
                fetus_name=fetus.fetus_name,
                fetus_gender=fetus.fetus_gender.value,
            )
            for fetus in dto.fetuses
        ])

        try:
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        await self.db.refresh(pregnancy)
        return pregnancy

    # 2. 태아 목록 조회 (응답 구성용)
    async def find_fetuses_by_pregnancy_id(self, pregnancy_id: int) -> list[Fetus]:
        result = await self.db.execute(
            select(Fetus).where(Fetus.pregnancy_id == pregnancy_id).order_by(Fetus.id)
        )
        return list(result.scalars().all())


# 주입 팩토리 메서드
def get_pregnancy_repository(db: AsyncSession = Depends(get_postgresql_db)):
    return PregnancyRepository(db)
