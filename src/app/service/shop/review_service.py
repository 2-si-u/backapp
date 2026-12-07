import math

from fastapi import Depends, HTTPException

from app.enum.babyshop_enum import PaymentStatusEnum
from app.model.shop.review_model import ShopReview
from app.repository.shop.review_repository import ReviewRepository, get_review_repository
from app.schema.common_schema import PageResponseDTO
from app.schema.shop.review_schema import ReviewCreateDTO, ReviewDTO, ReviewListDTO, ReviewSummaryDTO
from app.util.shop.mask_util import mask_name


class ReviewService:
    def __init__(self, repo: ReviewRepository):
        self.repo = repo

    # 1. 리뷰 목록 (평균 별점, 별점별 개수 포함)
    async def get_reviews(self, product_id: int, user_id: int | None, offset: int, limit: int) -> ReviewListDTO:
        counts = await self.repo.find_rating_counts(product_id)
        total = sum(counts.values())
        average = round(sum(rating * count for rating, count in counts.items()) / total, 1) if total else 0.0
        rows = await self.repo.find_reviews(product_id, offset, limit)

        return ReviewListDTO(
            summary=ReviewSummaryDTO(average=average, total_count=total, distribution={star: counts.get(star, 0) for star in range(5, 0, -1)}),
            reviews=PageResponseDTO[ReviewDTO](
                total_count=total,
                total_pages=max(1, math.ceil(total / limit)),
                offset=offset,
                limit=limit,
                items=[
                    ReviewDTO(
                        id=review.id, author=mask_name(name), rating=review.review_rating, title=review.review_title,
                        content=review.review_content, option=option, photos=review.review_photos,
                        created_at=review.review_created_at, is_mine=review.user_id == user_id,
                    )
                    for review, option, name in rows
                ],
            ),
        )

    # 2. 리뷰 작성: 결제를 마친 내 주문 상품에 한 번만
    async def create(self, user_id: int, dto: ReviewCreateDTO):
        found = await self.repo.find_order_item(user_id, dto.order_item_id)
        if found is None:
            raise HTTPException(status_code=404, detail="주문 상품을 찾을 수 없습니다.")
        item, order = found
        if order.payment_status != PaymentStatusEnum.PAID.value:
            raise HTTPException(status_code=409, detail="결제가 완료된 주문만 리뷰를 쓸 수 있습니다.")
        if await self.repo.exists_review(item.id):
            raise HTTPException(status_code=409, detail="이미 리뷰를 작성한 상품입니다.")

        await self.repo.add_review(ShopReview(
            review_rating=dto.rating, review_title=dto.title, review_content=dto.content, review_photos=dto.photos,
            user_id=user_id, product_id=item.product_id, order_item_id=item.id,
        ))


def get_review_service(repo: ReviewRepository = Depends(get_review_repository)):
    return ReviewService(repo)
