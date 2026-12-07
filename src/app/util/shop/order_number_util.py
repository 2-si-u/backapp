import secrets
from datetime import datetime

from app.config.shop.shop_config import KST


# 주문번호: 주문 시각(KST) + 4자리 난수. 결제 서비스의 주문 ID 로도 쓰입니다.
def generate_order_number() -> str:
    return f"{datetime.now(KST):%Y%m%d%H%M%S}{secrets.randbelow(10000):04d}"
