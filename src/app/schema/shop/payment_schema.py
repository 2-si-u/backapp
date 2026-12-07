from pydantic import Field

from app.schema.shop.base_schema import CamelDTO


# 결제창에서 돌아온 뒤 서버에 승인을 요청한다. 금액은 주문 금액과 같은지 서버가 확인한다.
class PaymentConfirmDTO(CamelDTO):
    payment_key: str = Field(min_length=1, max_length=200)
    order_number: str = Field(min_length=1, max_length=40)
    amount: int = Field(gt=0)
