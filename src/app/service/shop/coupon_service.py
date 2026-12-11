from fastapi import Depends

from app.config.shop.shop_config import TEST_COUPON_ENABLED
from app.repository.shop.coupon_repository import CouponRepository, get_coupon_repository
from app.schema.shop.coupon_schema import CouponDTO


class CouponService:
    def __init__(self, repo: CouponRepository):
        self.repo = repo

    async def get_coupons(self, user_id: int) -> list[CouponDTO]:
        if TEST_COUPON_ENABLED:
            await self.repo.ensure_test_coupon(user_id)
        rows = await self.repo.find_user_coupons(user_id)
        return [
            CouponDTO(
                id=user_coupon.id, name=coupon.coupon_name, type=coupon.coupon_type, value=coupon.coupon_value,
                min_price=coupon.coupon_min_price, expires_at=coupon.coupon_expires_at,
                used=user_coupon.user_coupon_used_at is not None,
            )
            for user_coupon, coupon in rows
        ]


def get_coupon_service(repo: CouponRepository = Depends(get_coupon_repository)):
    return CouponService(repo)
