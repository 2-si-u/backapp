from datetime import datetime

from pydantic import Field

from app.config.shop.shop_config import PHOTO_LIMIT
from app.enum.babyshop_enum import InquiryStatusEnum
from app.enum.shop.shop_enum import InquiryTypeEnum
from app.schema.shop.base_schema import CamelDTO


class InquiryCreateDTO(CamelDTO):
    product_id: int = Field(gt=0)
    type: InquiryTypeEnum
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=2000)
    is_secret: bool = False
    photos: list[str] = Field(default_factory=list, max_length=PHOTO_LIMIT)  # 업로드한 사진 주소


# 상품 문의 (앱 ProductQnaDTO 와 같은 필드 + 유형·제목·사진·비밀글)
class InquiryDTO(CamelDTO):
    id: int
    author: str
    type: InquiryTypeEnum
    title: str
    question: str
    answer: str | None = None
    status: InquiryStatusEnum
    photos: list[str]
    is_secret: bool
    is_mine: bool
    created_at: datetime
