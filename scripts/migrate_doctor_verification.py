"""기존 데이터를 삭제하지 않고 의료진 검증용 컬럼을 추가합니다."""
import asyncio
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
import os

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


async def main():
    engine = create_async_engine(os.environ["POSTGRESQL_DATABASE_URL"], echo=False)
    try:
        async with engine.begin() as connection:
            duplicates = await connection.scalar(text("SELECT COUNT(*) FROM (SELECT 1 FROM doctors GROUP BY doctor_provider, doctor_provider_id HAVING COUNT(*) > 1) AS duplicates"))
            if duplicates:
                raise RuntimeError("소셜 계정 중복이 있어 마이그레이션을 중단했습니다. 기존 데이터 확인이 필요합니다.")
            sql = (ROOT / "migrations/20261128_doctor_verification.sql").read_text(encoding="utf-8")
            for statement in sql.split("-- statement"):
                if statement.strip():
                    await connection.execute(text(statement.strip()))
        print("의료진 검증 마이그레이션 완료. 기존 데이터와 로그인 승인 상태는 유지했습니다.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
