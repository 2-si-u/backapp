import math

from fastapi import Depends, HTTPException

from app.enum.babyshop_enum import ProductSortEnum
from app.enum.shop.shop_enum import CategoryEnum, ImageKindEnum
from app.model.shop.product_detail_model import ProductFeature, ProductImage, ProductOption, ProductSpec
from app.repository.shop.product_repository import ProductRepository, get_product_repository
from app.schema.common_schema import PageResponseDTO
from app.schema.shop.product_schema import (
    LabelValueDTO, ProductDetailDTO, ProductDTO, ProductFeatureDTO, ProductOptionDTO,
)
from app.util.shop.price_util import calc_point
from app.util.shop.product_util import to_product_dto


class ProductService:
    def __init__(self, repo: ProductRepository):
        self.repo = repo

    # 1. 상품 목록 (카테고리, 정렬, 검색어, 페이지)
    async def get_products(
        self, category: CategoryEnum | None, sort: ProductSortEnum, keyword: str | None, offset: int, limit: int, user_id: int | None,
    ) -> PageResponseDTO[ProductDTO]:
        total, rows = await self.repo.find_products(category, sort, keyword, offset, limit, user_id)
        return PageResponseDTO[ProductDTO](
            total_count=total,
            total_pages=max(1, math.ceil(total / limit)),
            offset=offset,
            limit=limit,
            items=[to_product_dto(*row) for row in rows],
        )

    # 2. 상품 상세
    async def get_product(self, product_id: int, user_id: int | None) -> ProductDetailDTO:
        row = await self.repo.find_product(product_id, user_id)
        if row is None:
            raise HTTPException(status_code=404, detail="상품을 찾을 수 없습니다.")

        product = row[0]
        images = await self.repo.find_related(ProductImage, product_id, ProductImage.image_order, ProductImage.id)
        options = await self.repo.find_related(ProductOption, product_id, ProductOption.id)
        features = await self.repo.find_related(ProductFeature, product_id, ProductFeature.id)
        specs = await self.repo.find_related(ProductSpec, product_id, ProductSpec.id)
        gallery = [image.image_url for image in images if image.image_kind == ImageKindEnum.MAIN]

        return ProductDetailDTO(
            **to_product_dto(*row).model_dump(),
            images=gallery or ([product.product_image_url] if product.product_image_url else []),
            detail_images=[image.image_url for image in images if image.image_kind == ImageKindEnum.DETAIL],
            options=[
                ProductOptionDTO(id=o.id, name=o.option_name, color_code=o.option_color_code, image_url=o.option_image_url)
                for o in options
            ],
            features=[ProductFeatureDTO(title=f.feature_title, description=f.feature_description) for f in features],
            point=calc_point(product.product_price),
            info=[LabelValueDTO(label=s.spec_label, value=s.spec_value) for s in specs],
            inquiry_count=await self.repo.count_inquiries(product_id),
        )


def get_product_service(repo: ProductRepository = Depends(get_product_repository)):
    return ProductService(repo)
