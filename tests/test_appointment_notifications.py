import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.doctor_patient_api import active_mother
from app.api.user_api import router
from app.infrastructure.postgresql import get_postgresql_db
from app.model.user_notification_model import UserNotification
from app.schema.doctor_appointment_schema import AppointmentCreate
from app.service.doctor_appointment_service import DoctorAppointmentService, fingerprint


class AppointmentNotificationsTests(unittest.IsolatedAsyncioTestCase):
    async def test_first_save_creates_one_notice_and_retry_does_not_send_again(self):
        rows = []
        db = SimpleNamespace(add=rows.append, scalar=AsyncMock(return_value=None), commit=AsyncMock(), refresh=AsyncMock())
        background = Mock()
        values = AppointmentCreate(submission_key=uuid4(), title="방문", scheduled_at=datetime.now(timezone.utc) + timedelta(days=1))
        service = DoctorAppointmentService(db)
        service.care.require_care = AsyncMock(return_value=SimpleNamespace(id=20, user_id=7))

        async def commit():
            visit, notice = rows
            visit.id, notice.id = 42, 80
            visit.reservation_status = "SCHEDULED"
            visit.reservation_version = 1
            visit.reservation_updated_at = values.scheduled_at
            background.add_task.assert_not_called()

        db.commit.side_effect = commit
        await service.create(1, 20, values, background)
        self.assertIsInstance(rows[1], UserNotification)
        self.assertEqual(rows[1].user_id, 7)
        self.assertTrue(rows[1].link.startswith("/pregnancies/20/calenders?date="))
        self.assertEqual(background.add_task.call_args.args[1:], (7, 80))
        db.scalar.return_value = rows[0]
        rows[0].payload_hash = fingerprint(values)
        await service.create(1, 20, values, background)
        self.assertEqual(len(rows), 2)
        background.add_task.assert_called_once()

    def test_read_query_updates_only_the_selected_notification_for_this_member(self):
        db = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(rowcount=1)), commit=AsyncMock())
        app = FastAPI()
        app.include_router(router, prefix="/users")
        app.dependency_overrides[active_mother] = lambda: SimpleNamespace(id=7)
        app.dependency_overrides[get_postgresql_db] = lambda: db
        with TestClient(app) as client:
            result = client.post("/users/me/notifications/read?ids=42", headers={"Authorization": "Bearer test"})
        self.assertEqual(result.status_code, 200)
        statement = db.execute.call_args.args[0].compile()
        self.assertEqual(statement.params["user_id_1"], 7)
        self.assertEqual(statement.params["id_1"], [42])
        self.assertEqual(result.json()["data"]["updated"], 1)
