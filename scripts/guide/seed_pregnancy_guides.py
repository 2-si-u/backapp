"""임신정보 안내 글(data/guide/pregnancy_guides.json)을 DB 에 올립니다. 여러 번 실행하면 같은 글은 새 내용으로 갱신합니다."""
import asyncio
import json
import os
import sys
from datetime import date
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT / "src"))


async def main():
    from app.model.guide import PregnancyGuide

    items = json.loads((ROOT / "data/guide/pregnancy_guides.json").read_text(encoding="utf-8"))
    engine = create_async_engine(os.environ["POSTGRESQL_DATABASE_URL"], echo=False)
    created = updated = 0
    try:
        # 1. 테이블이 없으면 만든다.
        async with engine.begin() as connection:
            await connection.run_sync(PregnancyGuide.__table__.create, checkfirst=True)

        # 2. 글 ID 가 같으면 갱신하고, 없으면 추가한다.
        async with AsyncSession(engine) as db:
            for order, item in enumerate(items, start=1):
                guide = await db.scalar(select(PregnancyGuide).where(PregnancyGuide.guide_key == item["guide_key"]))
                values = {**item, "collected_at": date.fromisoformat(item["collected_at"]), "sort_order": order}
                if guide is None:
                    db.add(PregnancyGuide(**values))
                    created += 1
                else:
                    for field, value in values.items():
                        setattr(guide, field, value)
                    updated += 1
            await db.commit()
        print(f"Pregnancy guides complete; created {created}, updated {updated}.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
