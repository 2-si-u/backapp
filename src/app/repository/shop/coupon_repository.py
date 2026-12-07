from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgresql import get_postgresql_db
from app.model.shop.coupon_model import Coupon, UserCoupon


class CouponRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    # 내 쿠폰: (회원 쿠폰, 쿠폰 종류). 사용 안 한 쿠폰이 먼저 나온다.
    async def find_user_coupons(self, user_id: int):
        return (await self.db.execute(
            select(UserCoupon, Coupon)
            .join(Coupon, Coupon.id == UserCoupon.coupon_id)
            .where(UserCoupon.user_id == user_id)
            .order_by(UserCoupon.user_coupon_used_at.is_not(None), UserCoupon.id.desc())
        )).all()


def get_coupon_repository(db: AsyncSession = Depends(get_postgresql_db)):
    return CouponRepository(db)
