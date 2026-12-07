from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgresql import get_postgresql_db
from app.model.shop.order_model import ShopOrder, ShopOrderItem
from app.model.shop.review_model import ShopReview
from app.model.user_model import User


class ReviewRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    # 별점별 리뷰 개수 {별점: 개수}
    async def find_rating_counts(self, product_id: int) -> dict[int, int]:
        rows = (await self.db.execute(
            select(ShopReview.review_rating, func.count(ShopReview.id))
            .where(ShopReview.product_id == product_id)
            .group_by(ShopReview.review_rating)
        )).all()
        return {rating: count for rating, count in rows}

    # 최신순 리뷰: (리뷰, 구매 옵션, 작성자 이름)
    async def find_reviews(self, product_id: int, offset: int, limit: int):
        return (await self.db.execute(
            select(ShopReview, ShopOrderItem.item_option, User.user_name)
            .join(ShopOrderItem, ShopOrderItem.id == ShopReview.order_item_id)
            .join(User, User.id == ShopReview.user_id)
            .where(ShopReview.product_id == product_id)
            .order_by(ShopReview.id.desc())
            .offset(offset)
            .limit(limit)
        )).all()

    # 내 주문 상품과 그 주문: (주문 상품, 주문)
    async def find_order_item(self, user_id: int, order_item_id: int):
        return (await self.db.execute(
            select(ShopOrderItem, ShopOrder)
            .join(ShopOrder, ShopOrder.id == ShopOrderItem.order_id)
            .where(ShopOrderItem.id == order_item_id, ShopOrder.user_id == user_id)
        )).first()

    async def exists_review(self, order_item_id: int) -> bool:
        return await self.db.scalar(select(ShopReview.id).where(ShopReview.order_item_id == order_item_id)) is not None

    async def add_review(self, review: ShopReview):
        self.db.add(review)
        await self.db.commit()


def get_review_repository(db: AsyncSession = Depends(get_postgresql_db)):
    return ReviewRepository(db)
