from fastapi import APIRouter, Depends, Path, Query

from app.dependency.shop.optional_user_dependency import get_optional_user
from app.enum.babyshop_enum import ProductSortEnum
from app.enum.shop.shop_enum import CategoryEnum
from app.schema.common_schema import ApiResponseDTO, PageResponseDTO
from app.schema.shop.product_schema import ProductDetailDTO, ProductDTO
from app.schema.user_schema import UserClaimDTO
from app.service.shop.product_service import ProductService, get_product_service

# shop/__init__.py 에서 prefix="/babyshop" 아래로 묶어 main.py 에 등록합니다.
router = APIRouter()


# 상품 목록 (로그인하지 않아도 볼 수 있고, 로그인하면 좋아요 여부가 함께 나옵니다.)
@router.get("/products", response_model=ApiResponseDTO[PageResponseDTO[ProductDTO]])
async def get_products(
    category: CategoryEnum | None = Query(default=None),
    sort: ProductSortEnum = Query(default=ProductSortEnum.LATEST),
    keyword: str | None = Query(default=None, max_length=50),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=50),
    claims: UserClaimDTO | None = Depends(get_optional_user),
    service: ProductService = Depends(get_product_service),
):
    result = await service.get_products(category, sort, keyword, offset, limit, claims.id if claims else None)
    return ApiResponseDTO(success=True, message="상품 목록 조회 성공", data=result)


# 상품 상세
@router.get("/products/{product_id}", response_model=ApiResponseDTO[ProductDetailDTO])
async def get_product(
    product_id: int = Path(gt=0),
    claims: UserClaimDTO | None = Depends(get_optional_user),
    service: ProductService = Depends(get_product_service),
):
    result = await service.get_product(product_id, claims.id if claims else None)
    return ApiResponseDTO(success=True, message="상품 상세 조회 성공", data=result)
