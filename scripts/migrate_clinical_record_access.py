"""담당 연결과 독립된 기간별 검진 열람 승인·접근 로그. 기존 데이터에 권한을 부여하지 않습니다."""
import asyncio, os, sys
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import create_async_engine

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT / "src"))


async def main():
    import app.model
    from app.infrastructure.postgresql import Base
    from app.model.clinical_record_access_model import ClinicalRecordAccess, ClinicalRecordAccessEvent
    engine = create_async_engine(os.environ["POSTGRESQL_DATABASE_URL"], echo=False)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(lambda conn: Base.metadata.create_all(conn, tables=[ClinicalRecordAccess.__table__, ClinicalRecordAccessEvent.__table__]))
        print("Clinical record access tables ready; no permissions granted automatically.")
    finally: await engine.dispose()


if __name__ == "__main__": asyncio.run(main())
