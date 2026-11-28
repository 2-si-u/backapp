"""검진의 현재 값·기존 예측·검토 메모를 보존하고 버전별 이력 기반을 추가합니다."""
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
    from app.model.prenatal_record_revision_model import PrenatalRecordRevision
    engine = create_async_engine(os.environ["POSTGRESQL_DATABASE_URL"], echo=False)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(lambda conn: Base.metadata.create_all(conn, tables=[PrenatalRecordRevision.__table__]))
            sql = (ROOT / "migrations/20261128_record_revisions.sql").read_text(encoding="utf-8")
            for statement in sql.split("-- statement"):
                if statement.strip(): await connection.execute(text(statement))
        print("Record revision migration complete; clinical values and existing runs preserved.")
    finally: await engine.dispose()


if __name__ == "__main__": asyncio.run(main())
