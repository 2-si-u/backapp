"""기존 태아별 검진을 보존하고 임신 단위 검진·예측/검토 테이블을 추가합니다."""
import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


async def main():
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    import app.model
    from app.infrastructure.postgresql import Base
    from app.model.risk_analysis_model import RiskPredictionRun, RiskReviewNote
    engine = create_async_engine(os.environ["POSTGRESQL_DATABASE_URL"], echo=False)
    try:
        async with engine.begin() as connection:
            sql = (ROOT / "migrations/20261128_record_risk_foundation.sql").read_text(encoding="utf-8")
            for statement in sql.split("-- statement"):
                if statement.strip():
                    await connection.execute(text(statement))
            await connection.run_sync(lambda conn: Base.metadata.create_all(conn, tables=[RiskPredictionRun.__table__, RiskReviewNote.__table__]))
        print("검진·예측 기반 마이그레이션 완료. 기존 검진과 위험도 테이블은 보존했습니다.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
