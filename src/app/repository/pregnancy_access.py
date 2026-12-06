from sqlalchemy import exists, or_, select

from app.model.pregnancy_model import Pregnancy
from app.model.relationship_model import Relationship


def readable_pregnancy_query(pregnancy_id: int, user_id: int):
    """조회 가능한 임신 정보 쿼리: 본인 임신 또는 승인된(해제되지 않은) 보호자 연결이 있는 임신.

    보호자는 읽기만 가능합니다. 수정·삭제 같은 쓰기는 본인 임신(Pregnancy.user_id)만 허용해야 합니다.
    """
    approved_guardian = exists().where(
        Relationship.pregnancy_id == Pregnancy.id,
        Relationship.user_id == user_id,
        Relationship.relationship_status.is_(True),
        Relationship.relationship_revoked_at.is_(None),
    )
    return select(Pregnancy).where(Pregnancy.id == pregnancy_id, or_(Pregnancy.user_id == user_id, approved_guardian))
