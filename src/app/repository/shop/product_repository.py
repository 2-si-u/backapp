from fastapi import Depends
from sqlalchemy import func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.enum.babyshop_enum import PaymentStatusEnum, ProductSortEnum
from app.enum.shop.shop_enum import CategoryEnum
from app.infrastructure.postgresql import get_postgresql_db
from app.model.product_model import Product
from app.model.shop.cart_model import Wishlist
from app.model.shop.inquiry_model import ProductInquiry
from app.model.shop.order_model import ShopOrder, ShopOrderItem
from app.model.shop.review_model import ShopReview


class ProductRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    # 노출 중인 상품 + 할인 전 가격 + 평점·리뷰 수 + 좋아요 여부 (user_id 가 없으면 좋아요는 항상 false)
    def _stats_query(self, user_id: int | None):
        reviews = (
            select(
                ShopReview.product_id,
                func.avg(ShopReview.review_rating).label("rating"),
                func.count(ShopReview.id).label("review_count"),
            )
            .group_by(ShopReview.product_id)
            .subquery()
        )
        liked = (
            select(Wishlist.id).where(Wishlist.product_id == Product.id, Wishlist.user_id == user_id).exists()
            if user_id is not None
            else literal(False)
        )
        return (
            select(Product, Product.product_original_price, reviews.c.rating, reviews.c.review_count, liked.label("is_liked"))
            .outerjoin(reviews, reviews.c.product_id == Product.id)
            .where(Product.product_is_visible.is_(True))
        )

    # 상품 목록: (전체 개수, 행 목록)
    async def find_products(
        self, category: CategoryEnum | None, sort: ProductSortEnum, keyword: str | None, offset: int, limit: int, user_id: int | None,
    ):
        conditions = []
        if category is not None:
            conditions.append(Product.product_category == category.value)
        if keyword:
            conditions.append(or_(Product.name.ilike(f"%{keyword}%"), Product.product_seller.ilike(f"%{keyword}%")))

        query = self._stats_query(user_id).where(*conditions)
        if sort == ProductSortEnum.POPULAR:
            # 결제가 끝나고 취소되지 않은 주문의 수량이 많은 순
            sold = (
                select(ShopOrderItem.product_id, func.sum(ShopOrderItem.item_quantity).label("sold"))
                .join(ShopOrder, ShopOrder.id == ShopOrderItem.order_id)
                .where(ShopOrder.payment_status == PaymentStatusEnum.PAID.value, ShopOrder.order_cancelled_at.is_(None))
                .group_by(ShopOrderItem.product_id)
                .subquery()
            )
            query = query.outerjoin(sold, sold.c.product_id == Product.id)
            order_by = [func.coalesce(sold.c.sold, 0).desc(), Product.id.desc()]
        else:
            order_by = [{
                ProductSortEnum.LATEST: Product.id.desc(),
                ProductSortEnum.PRICE_LOW: Product.product_price.asc(),
                ProductSortEnum.PRICE_HIGH: Product.product_price.desc(),
            }[sort], Product.id.desc()]

        total = await self.db.scalar(
            select(func.count()).select_from(Product).where(Product.product_is_visible.is_(True), *conditions)
        )
        rows = (await self.db.execute(query.order_by(*order_by).offset(offset).limit(limit))).all()
        return total, rows

    async def find_product(self, product_id: int, user_id: int | None):
        return (await self.db.execute(self._stats_query(user_id).where(Product.id == product_id))).first()

    # 상품에 딸린 옵션·이미지·특징·정보표를 model 로 골라 가져온다.
    async def find_related(self, model, product_id: int, *order_by):
        return list((await self.db.scalars(select(model).where(model.product_id == product_id).order_by(*order_by))).all())

    async def count_inquiries(self, product_id: int) -> int:
        return await self.db.scalar(select(func.count(ProductInquiry.id)).where(ProductInquiry.product_id == product_id))


def get_product_repository(db: AsyncSession = Depends(get_postgresql_db)):
    return ProductRepository(db)
