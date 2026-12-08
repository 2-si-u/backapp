"""방문 일정 알림에 사용할 문구와 캘린더 경로를 만듭니다."""

from app.service.doctor_patient_service import KST
from app.service.user_notification_service import add_user_notification, deliver_notification_push


def visit_calendar_link(pregnancy_id, scheduled_at):
    date = scheduled_at.astimezone(KST).date().isoformat()
    return f"/pregnancies/{pregnancy_id}/calenders?date={date}"


def add_appointment_notification(db, pregnancy, scheduled_at):
    visit = scheduled_at.astimezone(KST)
    return add_user_notification(
        db, pregnancy.user_id, "APPOINTMENT_CREATED", "새 검진 방문 일정이 등록됐어요",
        f"{visit:%Y년 %m월 %d일 %H:%M} 방문 일정이 등록됐어요.",
        visit_calendar_link(pregnancy.id, visit),
    )


async def deliver_appointment_push(user_id: int, notification_id: int) -> None:
    await deliver_notification_push(user_id, notification_id, "새 검진 방문 일정이 등록됐어요.")
