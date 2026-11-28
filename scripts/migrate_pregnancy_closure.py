"""기존 태아별 종료 기록을 보존하고 산모 확인용 종료 요청 묶음을 추가합니다."""
import asyncio
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT / "src"))


async def main():
    import app.model
    from app.infrastructure.postgresql import Base
    from app.model.pregnancy_closure_model import PregnancyClosure
    engine = create_async_engine(os.environ["POSTGRESQL_DATABASE_URL"], echo=False)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(lambda conn: Base.metadata.create_all(conn, tables=[PregnancyClosure.__table__]))
            sql = (ROOT / "migrations/20261128_pregnancy_closure.sql").read_text(encoding="utf-8")
            for statement in sql.split("-- statement"):
                if statement.strip():
                    await connection.execute(text(statement))
        print("Pregnancy closure migration complete; existing rows preserved.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
