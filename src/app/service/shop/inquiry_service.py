import math

from fastapi import Depends, HTTPException

from app.model.shop.inquiry_model import ProductInquiry
from app.repository.shop.inquiry_repository import InquiryRepository, get_inquiry_repository
from app.schema.common_schema import PageResponseDTO
from app.schema.shop.inquiry_schema import InquiryCreateDTO, InquiryDTO
from app.util.shop.mask_util import mask_name

SECRET_TITLE = "비밀글입니다."


class InquiryService:
    def __init__(self, repo: InquiryRepository):
        self.repo = repo

    # 1. 문의 목록: 비밀글은 작성자 본인만 내용을 볼 수 있다.
    async def get_inquiries(self, product_id: int, user_id: int | None, offset: int, limit: int) -> PageResponseDTO[InquiryDTO]:
        total = await self.repo.count_inquiries(product_id)
        rows = await self.repo.find_inquiries(product_id, offset, limit)

        items = []
        for inquiry, name in rows:
            mine = inquiry.user_id == user_id
            hidden = inquiry.inquiry_is_secret and not mine
            items.append(InquiryDTO(
                id=inquiry.id,
                author=mask_name(name),
                type=inquiry.inquiry_type,
                title=SECRET_TITLE if hidden else inquiry.inquiry_title,
                question="" if hidden else inquiry.inquiry_content,
                answer=None if hidden else inquiry.inquiry_answer,
                status=inquiry.inquiry_status,
                photos=[] if hidden else inquiry.inquiry_photos,
                is_secret=inquiry.inquiry_is_secret,
                is_mine=mine,
                created_at=inquiry.inquiry_created_at,
            ))
        return PageResponseDTO[InquiryDTO](
            total_count=total, total_pages=max(1, math.ceil(total / limit)), offset=offset, limit=limit, items=items,
        )

    # 2. 문의 작성
    async def create(self, user_id: int, dto: InquiryCreateDTO):
        if not await self.repo.exists_product(dto.product_id):
            raise HTTPException(status_code=404, detail="상품을 찾을 수 없습니다.")
        await self.repo.add_inquiry(ProductInquiry(
            inquiry_type=dto.type.value, inquiry_title=dto.title, inquiry_content=dto.content, inquiry_photos=dto.photos,
            inquiry_is_secret=dto.is_secret, user_id=user_id, product_id=dto.product_id,
        ))


def get_inquiry_service(repo: InquiryRepository = Depends(get_inquiry_repository)):
    return InquiryService(repo)
