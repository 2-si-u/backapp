from fastapi import Depends
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.shop.shop_config import CART_QUANTITY_LIMIT
from app.infrastructure.postgresql import get_postgresql_db
from app.model.product_model import Product
from app.model.shop.cart_model import CartItem, Wishlist


class CartRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def exists_product(self, product_id: int) -> bool:
        return await self.db.scalar(
            select(Product.id).where(Product.id == product_id, Product.product_is_visible.is_(True))
        ) is not None

    # 1. 장바구니
    async def find_items(self, user_id: int):
        return (await self.db.execute(
            select(CartItem, Product, Product.product_original_price)
            .join(Product, Product.id == CartItem.product_id)
            .where(CartItem.user_id == user_id, Product.product_is_visible.is_(True))
            .order_by(CartItem.id.desc())
        )).all()

    async def find_item(self, user_id: int, item_id: int) -> CartItem | None:
        return await self.db.scalar(select(CartItem).where(CartItem.id == item_id, CartItem.user_id == user_id))

    # 같은 상품·옵션이 이미 있으면 수량만 더한다. (최대 수량까지)
    async def add_item(self, user_id: int, product_id: int, option: str, quantity: int):
        await self.db.execute(
            pg_insert(CartItem)
            .values(user_id=user_id, product_id=product_id, cart_option=option, cart_quantity=quantity)
            .on_conflict_do_update(
                constraint="uq_cart_user_product_option",
                set_={"cart_quantity": func.least(CartItem.cart_quantity + quantity, CART_QUANTITY_LIMIT)},
            )
        )
        await self.db.commit()

    async def update_quantity(self, item: CartItem, quantity: int):
        item.cart_quantity = quantity
        await self.db.commit()

    async def delete_item(self, item: CartItem):
        await self.db.delete(item)
        await self.db.commit()

    # 2. 좋아요
    async def find_wishlist(self, user_id: int):
        return (await self.db.execute(
            select(Product, Product.product_original_price)
            .join(Wishlist, Wishlist.product_id == Product.id)
            .where(Wishlist.user_id == user_id, Product.product_is_visible.is_(True))
            .order_by(Wishlist.id.desc())
        )).all()

    async def add_wish(self, user_id: int, product_id: int):
        await self.db.execute(
            pg_insert(Wishlist).values(user_id=user_id, product_id=product_id).on_conflict_do_nothing(constraint="uq_wishlist_user_product")
        )
        await self.db.commit()

    async def delete_wish(self, user_id: int, product_id: int):
        await self.db.execute(delete(Wishlist).where(Wishlist.user_id == user_id, Wishlist.product_id == product_id))
        await self.db.commit()


def get_cart_repository(db: AsyncSession = Depends(get_postgresql_db)):
    return CartRepository(db)
