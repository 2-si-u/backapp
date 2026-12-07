from fastapi import Depends, HTTPException

from app.model.shop.cart_model import CartItem
from app.repository.shop.cart_repository import CartRepository, get_cart_repository
from app.schema.shop.cart_schema import AddCartItemDTO, CartItemDTO
from app.schema.shop.product_schema import ProductDTO
from app.util.shop.product_util import to_product_dto


class CartService:
    def __init__(self, repo: CartRepository):
        self.repo = repo

    async def _get_product(self, product_id: int):
        if not await self.repo.exists_product(product_id):
            raise HTTPException(status_code=404, detail="상품을 찾을 수 없습니다.")

    async def _get_item(self, user_id: int, item_id: int) -> CartItem:
        item = await self.repo.find_item(user_id, item_id)
        if item is None:
            raise HTTPException(status_code=404, detail="장바구니 상품을 찾을 수 없습니다.")
        return item

    # 1. 장바구니
    async def get_items(self, user_id: int) -> list[CartItemDTO]:
        rows = await self.repo.find_items(user_id)
        return [
            CartItemDTO(id=item.id, product=to_product_dto(product, original_price), quantity=item.cart_quantity, option=item.cart_option)
            for item, product, original_price in rows
        ]

    async def add_item(self, user_id: int, dto: AddCartItemDTO):
        await self._get_product(dto.product_id)
        await self.repo.add_item(user_id, dto.product_id, dto.option, dto.quantity)

    async def update_quantity(self, user_id: int, item_id: int, quantity: int):
        await self.repo.update_quantity(await self._get_item(user_id, item_id), quantity)

    async def delete_item(self, user_id: int, item_id: int):
        await self.repo.delete_item(await self._get_item(user_id, item_id))

    # 2. 좋아요
    async def get_wishlist(self, user_id: int) -> list[ProductDTO]:
        rows = await self.repo.find_wishlist(user_id)
        return [to_product_dto(product, original_price, is_liked=True) for product, original_price in rows]

    async def add_wish(self, user_id: int, product_id: int):
        await self._get_product(product_id)
        await self.repo.add_wish(user_id, product_id)

    async def delete_wish(self, user_id: int, product_id: int):
        await self.repo.delete_wish(user_id, product_id)


def get_cart_service(repo: CartRepository = Depends(get_cart_repository)):
    return CartService(repo)
