from fastapi import Depends
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.shop.shop_config import TEST_COUPON_NAME
from app.enum.shop.shop_enum import CouponTypeEnum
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

    # 확인용 쿠폰이 없으면 만들고, 이 회원에게 없으면 지급한다.
    async def ensure_test_coupon(self, user_id: int):
        # 동시에 요청이 와도 쿠폰 종류가 두 번 만들어지지 않게 잠근다. (커밋하면 풀린다)
        await self.db.execute(text("SELECT pg_advisory_xact_lock(hashtext('shop_test_coupon'))"))
        coupon_id = await self.db.scalar(select(Coupon.id).where(Coupon.coupon_name == TEST_COUPON_NAME).limit(1))
        if coupon_id is None:
            coupon = Coupon(coupon_name=TEST_COUPON_NAME, coupon_type=CouponTypeEnum.PERCENT.value, coupon_value=100)
            self.db.add(coupon)
            await self.db.flush()
            coupon_id = coupon.id
        await self.db.execute(
            insert(UserCoupon).values(user_id=user_id, coupon_id=coupon_id)
            .on_conflict_do_nothing(constraint="uq_user_coupon")
        )
        await self.db.commit()


def get_coupon_repository(db: AsyncSession = Depends(get_postgresql_db)):
    return CouponRepository(db)
