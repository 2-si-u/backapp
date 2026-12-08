from datetime import datetime

from pydantic import Field

from app.config.shop.shop_config import PHOTO_LIMIT
from app.schema.common_schema import PageResponseDTO
from app.schema.shop.base_schema import CamelDTO


class ReviewCreateDTO(CamelDTO):
    order_item_id: int = Field(gt=0)
    rating: int = Field(ge=1, le=5)
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=2000)
    photos: list[str] = Field(default_factory=list, max_length=PHOTO_LIMIT)  # 업로드한 사진 주소


class ReviewDTO(CamelDTO):
    id: int
    author: str
    rating: int
    title: str
    content: str
    option: str
    photos: list[str]
    created_at: datetime
    is_mine: bool


class ReviewSummaryDTO(CamelDTO):
    average: float
    total_count: int
    distribution: dict[int, int]  # 별점별 개수 (5점 -> 1점)


class ReviewListDTO(CamelDTO):
    summary: ReviewSummaryDTO
    reviews: PageResponseDTO[ReviewDTO]
