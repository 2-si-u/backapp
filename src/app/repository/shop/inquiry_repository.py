from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.postgresql import get_postgresql_db
from app.model.product_model import Product
from app.model.shop.inquiry_model import ProductInquiry
from app.model.user_model import User


class InquiryRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def exists_product(self, product_id: int) -> bool:
        return await self.db.scalar(
            select(Product.id).where(Product.id == product_id, Product.product_is_visible.is_(True))
        ) is not None

    async def count_inquiries(self, product_id: int) -> int:
        return await self.db.scalar(select(func.count(ProductInquiry.id)).where(ProductInquiry.product_id == product_id))

    # 최신순 문의: (문의, 작성자 이름)
    async def find_inquiries(self, product_id: int, offset: int, limit: int):
        return (await self.db.execute(
            select(ProductInquiry, User.user_name)
            .join(User, User.id == ProductInquiry.user_id)
            .where(ProductInquiry.product_id == product_id)
            .order_by(ProductInquiry.id.desc())
            .offset(offset)
            .limit(limit)
        )).all()

    async def add_inquiry(self, inquiry: ProductInquiry):
        self.db.add(inquiry)
        await self.db.commit()


def get_inquiry_repository(db: AsyncSession = Depends(get_postgresql_db)):
    return InquiryRepository(db)
