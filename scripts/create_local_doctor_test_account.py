"""사용자 요청 개발 계정. 기존 일반 회원의 실제 네이버 식별자만 재사용합니다."""
import asyncio
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
from dotenv import load_dotenv
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT / "src"))
from app.infrastructure.postgresql import AsyncSessionLocal, engine
import app.model
from app.model.user_model import User
from app.model.doctor_model import Doctor


async def main():
    if os.getenv("APP_ENV", "dev") != "dev":
        raise RuntimeError("개발 환경에서만 사용할 수 있습니다.")
    if os.getenv("DOCTOR_NAVER_CLIENT_ID", os.getenv("NAVER_CLIENT_ID")) != os.getenv("NAVER_CLIENT_ID"):
        raise RuntimeError("일반 회원과 의료진의 네이버 앱이 달라 식별자를 재사용할 수 없습니다.")
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.user_provider == "NAVER", User.user_email == "jin05103@naver.com"))).scalar_one_or_none()
        if user is None or not user.user_status or user.user_deleted_at:
            raise RuntimeError("실제 네이버 로그인이 확인된 회원이 없습니다. 먼저 네이버 로그인이 필요합니다.")
        doctor = (await db.execute(select(Doctor).where(Doctor.doctor_provider == "NAVER", Doctor.doctor_provider_id == user.user_provider_id))).scalar_one_or_none()
        if doctor:
            print("해당 네이버 의료진 계정이 이미 있습니다. 기존 계정은 변경하지 않았습니다.")
            return
        db.add(Doctor(doctor_name="오준승", doctor_phone=user.user_phone, doctor_profession="의사",
            doctor_hospital="개발용 테스트 계정", doctor_provider="NAVER", doctor_provider_id=user.user_provider_id,
            doctor_email="jin05103@naver.com", doctor_status=True, doctor_verification_status=True,
            doctor_review_status="APPROVED", doctor_reviewed_at=datetime.now(timezone.utc)))
        await db.commit()
        print("요청한 네이버 개발용 승인 계정을 생성했습니다. 실제 면허 심사를 완료한 계정은 아닙니다.")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
