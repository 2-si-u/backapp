from fastapi import APIRouter

from app.api.shop import cart_api, coupon_api, inquiry_api, order_api, payment_api, product_api, review_api

# 베이비샵 API 를 하나로 묶는다. main.py 에서 이 router 를 prefix="/babyshop" 로 한 번만 등록하면 된다.
router = APIRouter()
for module in (product_api, cart_api, order_api, payment_api, review_api, inquiry_api, coupon_api):
    router.include_router(module.router)
