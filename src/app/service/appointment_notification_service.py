"""산모 알림은 예약과 함께 저장하고 푸시는 커밋 뒤 전송합니다."""

import logging
import os

import httpx
from sqlalchemy import delete, select

from app.infrastructure.postgresql import AsyncSessionLocal
from app.model.user_notification_model import UserNotification
from app.model.user_push_device_model import UserPushDevice
from app.service.doctor_patient_service import KST

logger = logging.getLogger(__name__)


def visit_calendar_link(pregnancy_id, scheduled_at):
    date = scheduled_at.astimezone(KST).date().isoformat()
    return f"/pregnancies/{pregnancy_id}/calenders?date={date}"


def add_appointment_notification(db, pregnancy, scheduled_at):
    visit = scheduled_at.astimezone(KST)
    item = UserNotification(
        user_id=pregnancy.user_id,
        notification_type="APPOINTMENT_CREATED",
        title="새 검진 방문 일정이 등록됐어요",
        body=f"{visit:%Y년 %m월 %d일 %H:%M} 방문 일정이 등록됐어요.",
        link=visit_calendar_link(pregnancy.id, visit),
    )
    db.add(item)
    return item


async def send_visit_push(user_id: int, body: str, data: dict) -> None:
    async with AsyncSessionLocal() as db:
        tokens = list(await db.scalars(select(UserPushDevice.expo_token).where(UserPushDevice.user_id == user_id)))
    if not tokens:
        return
    access_token = os.getenv("EXPO_PUSH_ACCESS_TOKEN")
    headers = {"Authorization": f"Bearer {access_token}"} if access_token else {}
    # 잠금 화면에는 일정 정보 대신 일반 문구만 표시합니다.
    async with httpx.AsyncClient(timeout=8) as client:
        for start in range(0, len(tokens), 100):
            batch = tokens[start:start + 100]
            messages = [{"to": token, "title": "NESTEP", "body": body,
                         "sound": "default", "channelId": "appointments",
                         "data": data} for token in batch]
            response = await client.post("https://exp.host/--/api/v2/push/send", json=messages, headers=headers)
            response.raise_for_status()
            tickets = response.json().get("data", [])
            if len(tickets) != len(batch):
                logger.warning("Expo 푸시 접수 결과의 개수가 일치하지 않습니다.")
                continue
            invalid = [token for token, ticket in zip(batch, tickets)
                       if ticket.get("details", {}).get("error") == "DeviceNotRegistered"]
            if invalid:
                async with AsyncSessionLocal() as db:
                    await db.execute(delete(UserPushDevice).where(
                        UserPushDevice.user_id == user_id, UserPushDevice.expo_token.in_(invalid),
                    ))
                    await db.commit()
            if any(ticket.get("status") == "error" for ticket in tickets):
                logger.warning("일부 예약 푸시 요청을 Expo가 접수하지 못했습니다.")


async def deliver_appointment_push(user_id: int, notification_id: int) -> None:
    try:
        await send_visit_push(user_id, "새 검진 방문 일정이 등록됐어요.", {"notificationId": notification_id})
    except Exception:
        # 에러 응답에 기기 토큰이 포함될 수 있어 예외 본문은 기록하지 않습니다.
        logger.warning("예약 푸시 전송에 실패했습니다.")
