from datetime import timedelta, timezone

KST = timezone(timedelta(hours=9))  # UTC+9

# 베이비샵 기준값. 금액은 웹·앱이 아니라 서버가 이 값으로 계산합니다.
FREE_SHIPPING_PRICE = 30000  # 상품 금액이 이 이상이면 배송비 무료
SHIPPING_FEE = 3000          # 기본 배송비
POINT_RATE = 0.01            # 적립률 (1%)
CART_QUANTITY_LIMIT = 99     # 한 상품의 최대 수량
RETURN_PERIOD_DAYS = 7       # 배송 완료 후 교환·반품을 신청할 수 있는 기간
PHOTO_LIMIT = 5              # 리뷰·문의 사진 최대 장수

# 확인용 전액 무료 쿠폰 (모든 회원에게 지급되고, 써도 없어지지 않습니다). 배포 전에는 False 로 바꾸세요.
TEST_COUPON_ENABLED = True
TEST_COUPON_NAME = "확인용 전액 무료 쿠폰"
