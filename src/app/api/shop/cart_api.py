from fastapi import APIRouter, Depends, Path, status

from app.dependency.auth_dependency import get_current_user
from app.schema.common_schema import ApiResponseDTO
from app.schema.shop.cart_schema import AddCartItemDTO, CartItemDTO, UpdateCartQuantityDTO
from app.schema.shop.product_schema import ProductDTO
from app.schema.user_schema import UserClaimDTO
from app.service.shop.cart_service import CartService, get_cart_service

router = APIRouter()


# 1. 장바구니
@router.get("/cart", response_model=ApiResponseDTO[list[CartItemDTO]])
async def get_cart_items(claims: UserClaimDTO = Depends(get_current_user), service: CartService = Depends(get_cart_service)):
    result = await service.get_items(claims.id)
    return ApiResponseDTO(success=True, message="장바구니 조회 성공", data=result)


@router.post("/cart", response_model=ApiResponseDTO[None], status_code=status.HTTP_201_CREATED)
async def add_cart_item(
    dto: AddCartItemDTO,
    claims: UserClaimDTO = Depends(get_current_user),
    service: CartService = Depends(get_cart_service),
):
    await service.add_item(claims.id, dto)
    return ApiResponseDTO(success=True, message="장바구니 담기 성공")


@router.patch("/cart/{item_id}", response_model=ApiResponseDTO[None])
async def update_cart_quantity(
    dto: UpdateCartQuantityDTO,
    item_id: int = Path(gt=0),
    claims: UserClaimDTO = Depends(get_current_user),
    service: CartService = Depends(get_cart_service),
):
    await service.update_quantity(claims.id, item_id, dto.quantity)
    return ApiResponseDTO(success=True, message="수량 변경 성공")


@router.delete("/cart/{item_id}", response_model=ApiResponseDTO[None])
async def delete_cart_item(
    item_id: int = Path(gt=0),
    claims: UserClaimDTO = Depends(get_current_user),
    service: CartService = Depends(get_cart_service),
):
    await service.delete_item(claims.id, item_id)
    return ApiResponseDTO(success=True, message="장바구니 삭제 성공")


# 2. 좋아요
@router.get("/wishlist", response_model=ApiResponseDTO[list[ProductDTO]])
async def get_wishlist(claims: UserClaimDTO = Depends(get_current_user), service: CartService = Depends(get_cart_service)):
    result = await service.get_wishlist(claims.id)
    return ApiResponseDTO(success=True, message="좋아요 목록 조회 성공", data=result)


@router.post("/wishlist/{product_id}", response_model=ApiResponseDTO[None], status_code=status.HTTP_201_CREATED)
async def add_wish(
    product_id: int = Path(gt=0),
    claims: UserClaimDTO = Depends(get_current_user),
    service: CartService = Depends(get_cart_service),
):
    await service.add_wish(claims.id, product_id)
    return ApiResponseDTO(success=True, message="좋아요 추가 성공")


@router.delete("/wishlist/{product_id}", response_model=ApiResponseDTO[None])
async def delete_wish(
    product_id: int = Path(gt=0),
    claims: UserClaimDTO = Depends(get_current_user),
    service: CartService = Depends(get_cart_service),
):
    await service.delete_wish(claims.id, product_id)
    return ApiResponseDTO(success=True, message="좋아요 취소 성공")
