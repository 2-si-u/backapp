from app.schema.shop.base_schema import CamelDTO


# 상품 (앱 ProductDTO 와 같은 필드)
class ProductDTO(CamelDTO):
    id: int
    name: str
    price: int
    description: str | None = None
    image_url: str | None = None
    category: str
    seller: str
    external_url: str | None = None
    discount_rate: int = 0
    original_price: int | None = None
    rating: float = 0
    review_count: int = 0
    is_free_shipping: bool = False
    is_liked: bool = False


class ProductOptionDTO(CamelDTO):
    id: int
    name: str
    color_code: str | None = None
    image_url: str | None = None


class ProductFeatureDTO(CamelDTO):
    title: str
    description: str


class LabelValueDTO(CamelDTO):
    label: str
    value: str


# 상품 상세 (상품 정보 + 갤러리·상세 이미지·옵션·특징·정보표)
class ProductDetailDTO(ProductDTO):
    images: list[str]
    detail_images: list[str]
    options: list[ProductOptionDTO]
    features: list[ProductFeatureDTO]
    point: int
    info: list[LabelValueDTO]
    inquiry_count: int
