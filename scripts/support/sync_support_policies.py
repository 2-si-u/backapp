"""정부 지원 정책을 한 번 수집합니다.

실행 (backapp 폴더에서): python scripts/support/sync_support_policies.py
"""
import asyncio
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT / "src"))


# 환경변수 확인 → 테이블 준비 → 수집 → 결과 출력. 종료 코드: 성공 0, 그 밖 1
async def main() -> int:
    api_key = os.getenv("SUPPORT_GOV24_API_KEY", "").strip()
    if not api_key:
        print("수집하지 않았습니다: SUPPORT_GOV24_API_KEY 가 없습니다.\n"
              "공공데이터포털에서 '행정안전부_대한민국 공공서비스(혜택) 정보'를 활용신청하고\n"
              "일반 인증키(Decoding)를 backapp/.env 에 넣어 주세요.")
        return 1
    if not os.getenv("POSTGRESQL_DATABASE_URL"):
        print("수집하지 않았습니다: POSTGRESQL_DATABASE_URL 이 없습니다.")
        return 1

    from app.infrastructure.postgresql import Base, engine
    from app.model.support import SupportPolicy, SupportSyncRun
    from app.service.support.support_sync_service import SupportSyncRunningError, run_support_sync

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        async with engine.begin() as connection:  # 테이블이 없으면 만든다.
            await connection.run_sync(Base.metadata.create_all, tables=[SupportPolicy.__table__, SupportSyncRun.__table__])
        result = await run_support_sync()
    except SupportSyncRunningError as error:
        print(f"수집하지 않았습니다: {error}")
        return 1
    finally:
        await engine.dispose()
    print(result.model_dump_json(indent=2))
    return 0 if result.status == "SUCCESS" else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
