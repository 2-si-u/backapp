"""관리자가 선택한 회원에게 보내는 공지 알람. 알림함에 저장하고 푸시는 커밋 뒤 전송합니다."""

import logging
import os

import httpx
from sqlalchemy import delete, select

from app.infrastructure.postgresql import AsyncSessionLocal
from app.model.user_push_device_model import UserPushDevice

logger = logging.getLogger(__name__)


async def send_member_notice_push(user_ids: list[int], title: str, body: str) -> None:
    try:
        async with AsyncSessionLocal() as db:
            tokens = []
            for start in range(0, len(user_ids), 1000):
                tokens += await db.scalars(select(UserPushDevice.expo_token).where(UserPushDevice.user_id.in_(user_ids[start:start + 1000])))
        if not tokens:
            return
        access_token = os.getenv("EXPO_PUSH_ACCESS_TOKEN")
        headers = {"Authorization": f"Bearer {access_token}"} if access_token else {}
        async with httpx.AsyncClient(timeout=8) as client:
            for start in range(0, len(tokens), 100):
                batch = tokens[start:start + 100]
                messages = [{"to": token, "title": title, "body": body, "sound": "default"} for token in batch]
                response = await client.post("https://exp.host/--/api/v2/push/send", json=messages, headers=headers)
                response.raise_for_status()
                tickets = response.json().get("data", [])
                if len(tickets) != len(batch):
                    continue
                invalid = [token for token, ticket in zip(batch, tickets)
                           if ticket.get("details", {}).get("error") == "DeviceNotRegistered"]
                if invalid:
                    async with AsyncSessionLocal() as db:
                        await db.execute(delete(UserPushDevice).where(UserPushDevice.expo_token.in_(invalid)))
                        await db.commit()
    except Exception:
        # 에러 응답에 기기 토큰이 포함될 수 있어 예외 본문은 기록하지 않습니다.
        logger.warning("회원 공지 푸시 전송에 실패했습니다.")
