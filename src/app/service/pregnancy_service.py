from fastapi import Depends, HTTPException

from app.repository.pregnancy_repository import PregnancyRepository, get_pregnancy_repository
from app.schema.pregnancy_schema import PregnancyCreateDTO, PregnancyVO
from app.schema.fetus_schema import FetusVO


class PregnancyService:

    def __init__(self, repo: PregnancyRepository):
        self.repo = repo

    # 로그인한 사용자의 현재 임신 중(PREBIRTH) 정보 조회 (없으면 None)
    async def get_current_pregnancy(self, user_id: int) -> PregnancyVO | None:
        pregnancy = await self.repo.find_prebirth_by_user_id(user_id)
        if pregnancy is None:
            return None
        return PregnancyVO.model_validate(pregnancy, from_attributes=True)

    # 임신 정보 + 태아 정보 등록
    async def create_pregnancy(self, user_id: int, dto: PregnancyCreateDTO) -> dict:
        # 임신 중(PREBIRTH)인 정보가 이미 있으면 등록 불가 (수정만 가능)
        if await self.repo.exists_prebirth_by_user_id(user_id):
            raise HTTPException(status_code=409, detail="이미 등록된 임신 정보가 있습니다. 정보를 수정해 주세요.")

        pregnancy = await self.repo.create_pregnancy_with_fetuses(user_id, dto)
        fetuses = await self.repo.find_fetuses_by_pregnancy_id(pregnancy.id)
        return {
            "pregnancy": PregnancyVO.model_validate(pregnancy, from_attributes=True),
            "fetuses": [FetusVO.model_validate(f, from_attributes=True) for f in fetuses],
        }


# 레포지토리 주입 팩토리 함수
def get_pregnancy_service(repo: PregnancyRepository = Depends(get_pregnancy_repository)):
    return PregnancyService(repo)
