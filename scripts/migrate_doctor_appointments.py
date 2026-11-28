"""기존 예약과 nullable 외래키를 보존하는 방문 일정 마이그레이션. 재실행 가능합니다."""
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
            sql = (ROOT / "migrations/20261128_doctor_appointments.sql").read_text(encoding="utf-8")
            for statement in sql.split("-- statement"):
                if statement.strip():
                    await connection.execute(text(statement))
        print("방문 일정 마이그레이션 완료. 기존 예약을 보존했습니다.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
