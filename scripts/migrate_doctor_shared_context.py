"""공유 설정은 기존 행에도 모두 false로 추가하며, 공유한 것으로 간주하지 않습니다."""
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
            sql = (ROOT / "migrations/20261128_doctor_shared_context.sql").read_text(encoding="utf-8")
            for statement in sql.split("-- statement"):
                if statement.strip(): await connection.execute(text(statement))
        print("Doctor sharing migration complete; existing data remains private.")
    finally: await engine.dispose()


if __name__ == "__main__": asyncio.run(main())
