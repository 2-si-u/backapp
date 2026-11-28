"""코드 연결 이력은 유지하면서 요청·수락 방식에 필요한 컬럼을 추가합니다."""
import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


async def main():
    engine = create_async_engine(os.environ["POSTGRESQL_DATABASE_URL"], echo=False)
    try:
        async with engine.begin() as connection:
            sql = (ROOT / "migrations/20261128_patient_requests.sql").read_text(encoding="utf-8")
            for statement in sql.split("-- statement"):
                if statement.strip():
                    await connection.execute(text(statement))
        print("연결 요청 마이그레이션 완료. 기존 연결 이력은 유지했습니다.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
