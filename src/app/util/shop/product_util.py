from app.config.shop.shop_config import FREE_SHIPPING_PRICE
from app.model.product_model import Product
from app.schema.shop.product_schema import ProductDTO
from app.util.shop.price_util import calc_discount_rate


# 상품 모델 + 추가 정보를 응답 DTO 로 바꾼다. (목록·상세·장바구니·좋아요가 함께 쓴다)
def to_product_dto(
    product: Product,
    original_price: int | None = None,
    rating: float | None = None,
    review_count: int | None = None,
    is_liked: bool = False,
) -> ProductDTO:
    return ProductDTO(
        id=product.id,
        name=product.name,
        price=product.product_price,
        description=product.product_description,
        image_url=product.product_image_url,
        category=product.product_category,
        seller=product.product_seller,
        external_url=product.product_external_url,
        discount_rate=calc_discount_rate(product.product_price, original_price),
        original_price=original_price,
        rating=round(float(rating or 0), 1),
        review_count=review_count or 0,
        is_free_shipping=product.product_price >= FREE_SHIPPING_PRICE,
        is_liked=is_liked,
    )
