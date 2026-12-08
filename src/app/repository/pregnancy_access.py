"""임신 정보 "조회" 권한: 산모 본인 또는 산모가 승인한 보호자.

추가·수정·삭제에는 쓰지 않습니다. 쓰기는 Pregnancy.user_id로 본인만 허용합니다.
"""
from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.model.pregnancy_model import Pregnancy
from app.model.relationship_model import Relationship
from app.model.user_model import User


def readable_by(user_id: int):
    guardian, mother = aliased(User), aliased(User)
    return or_(
        Pregnancy.user_id == user_id,
        # 승인됐고 해제되지 않은 연결이며, 보호자와 산모 모두 이용 중인 회원이어야 합니다.
        exists().where(
            Relationship.pregnancy_id == Pregnancy.id,
            Relationship.user_id == user_id,
            Relationship.relationship_status.is_(True),
            Relationship.relationship_revoked_at.is_(None),
            guardian.id == Relationship.user_id,
            guardian.user_status.is_(True), guardian.user_deleted_at.is_(None),
            mother.id == Pregnancy.user_id,
            mother.user_status.is_(True), mother.user_deleted_at.is_(None),
        ),
    )


async def find_readable_pregnancy(db: AsyncSession, pregnancy_id: int, user_id: int) -> Pregnancy | None:
    return await db.scalar(select(Pregnancy).where(Pregnancy.id == pregnancy_id, readable_by(user_id)))
