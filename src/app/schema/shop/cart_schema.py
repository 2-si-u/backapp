from pydantic import Field

from app.config.shop.shop_config import CART_QUANTITY_LIMIT
from app.schema.shop.base_schema import CamelDTO
from app.schema.shop.product_schema import ProductDTO


class CartItemDTO(CamelDTO):
    id: int
    product: ProductDTO
    quantity: int
    option: str = ""


# 장바구니 담기
class AddCartItemDTO(CamelDTO):
    product_id: int = Field(gt=0)
    quantity: int = Field(default=1, ge=1, le=CART_QUANTITY_LIMIT)
    option: str = Field(default="", max_length=100)


# 장바구니 수량 변경
class UpdateCartQuantityDTO(CamelDTO):
    quantity: int = Field(ge=1, le=CART_QUANTITY_LIMIT)
