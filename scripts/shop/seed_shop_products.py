"""베이비샵 상품(data/shop/shop_products.json)을 DB 에 올립니다. 여러 번 실행해도 같은 이름의 상품은 다시 만들지 않습니다."""
import asyncio
import json
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT / "src"))


async def has_rows(db, model, product_id):
    return await db.scalar(select(model.id).where(model.product_id == product_id).limit(1)) is not None


async def main():
    import app.model
    import app.model.shop
    from app.infrastructure.postgresql import Base
    from app.model.product_model import Product
    from app.model.shop.product_detail_model import ProductFeature, ProductImage, ProductOption, ProductSpec
    from app.enum.shop.shop_enum import ImageKindEnum

    items = json.loads((ROOT / "data/shop/shop_products.json").read_text(encoding="utf-8"))
    engine = create_async_engine(os.environ["POSTGRESQL_DATABASE_URL"], echo=False)
    created = updated = 0
    try:
        # 1. products 에 할인 전 가격 컬럼을 추가하고, 새 테이블을 만든다. (이미 있으면 건너뜀)
        async with engine.begin() as connection:
            await connection.execute(text((ROOT / "migrations/shop/20261207_shop_products.sql").read_text(encoding="utf-8")))
            await connection.run_sync(Base.metadata.create_all)

        # 2. 상품과 옵션·이미지·특징·정보표를 올린다. 이미 있는 상품은 비어 있는 값만 채운다.
        async with AsyncSession(engine) as db:
            for item in items:
                product = await db.scalar(select(Product).where(Product.name == item["name"]))
                if product is None:
                    product = Product(
                        name=item["name"], product_category=item["category"], product_seller=item["seller"],
                        product_description=item["description"], product_image_url=item["images"][0],
                        product_price=item["price"], product_original_price=item["original_price"], product_is_visible=True,
                    )
                    db.add(product)
                    await db.flush()
                    created += 1
                else:
                    product.product_original_price = product.product_original_price or item["original_price"]
                    product.product_image_url = product.product_image_url or item["images"][0]
                    updated += 1

                if not await has_rows(db, ProductImage, product.id):
                    db.add_all(
                        [ProductImage(product_id=product.id, image_url=url, image_kind=ImageKindEnum.MAIN.value, image_order=i) for i, url in enumerate(item["images"])]
                        + [ProductImage(product_id=product.id, image_url=url, image_kind=ImageKindEnum.DETAIL.value, image_order=i) for i, url in enumerate(item["detail_images"])]
                    )
                if not await has_rows(db, ProductOption, product.id):
                    db.add_all([ProductOption(product_id=product.id, option_name=o["name"], option_color_code=o["color_code"]) for o in item["options"]])
                if not await has_rows(db, ProductFeature, product.id):
                    db.add_all([ProductFeature(product_id=product.id, feature_title=f["title"], feature_description=f["description"]) for f in item["features"]])
                if not await has_rows(db, ProductSpec, product.id):
                    db.add_all([ProductSpec(product_id=product.id, spec_label=s["label"], spec_value=s["value"]) for s in item["specs"]])
            await db.commit()
        print(f"Shop products complete; created {created}, already existed {updated}.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
