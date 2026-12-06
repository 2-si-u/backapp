import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.doctor_patient_api import active_mother
from app.api.user_api import router
from app.infrastructure.postgresql import get_postgresql_db
from app.service.appointment_reminder_service import claim_reminder, due_reminders
from app.service.doctor_patient_service import KST


def at(hour, minute=0):
    return datetime(2026, 12, 8, hour, minute, tzinfo=KST)


class ReminderTimeTests(unittest.TestCase):
    def test_afternoon_visit_uses_nine_am_and_one_hour_before(self):
        visit = at(15, 30)
        created = at(9) - timedelta(days=1)
        self.assertEqual(list(due_reminders(at(9), visit, created)), [("SAME_DAY", at(0))])
        self.assertEqual(list(due_reminders(at(14, 30), visit, created)), [("ONE_HOUR", visit)])
        self.assertEqual(list(due_reminders(at(14, 29), visit, created)), [])
        self.assertEqual(list(due_reminders(at(14, 35), visit, created)), [])

    def test_early_visit_reminder_is_moved_earlier_and_late_booking_does_not_catch_up(self):
        visit = at(8, 30)
        self.assertEqual(list(due_reminders(at(6, 30), visit, at(0))), [("SAME_DAY", at(0))])
        self.assertEqual(list(due_reminders(at(7, 30), visit, at(0))), [("ONE_HOUR", visit)])
        self.assertEqual(list(due_reminders(at(7, 32), visit, at(7, 31))), [])

    def test_reminder_link_resolves_current_date_and_scopes_to_owner(self):
        visit = SimpleNamespace(pregnancy_id=20, reservations_date=at(14))
        result = SimpleNamespace(one_or_none=lambda: (visit, 7))
        db = SimpleNamespace(execute=AsyncMock(return_value=result))
        app = FastAPI()
        app.include_router(router, prefix="/users")
        app.dependency_overrides[active_mother] = lambda: SimpleNamespace(id=7)
        app.dependency_overrides[get_postgresql_db] = lambda: db
        with TestClient(app) as client:
            path = "/users/me/appointment-reminders/42"
            response = client.get(path)
            self.assertEqual(response.json()["data"]["link"], "/pregnancies/20/calenders?date=2026-12-08")
            statement = db.execute.call_args.args[0]
            self.assertEqual(statement.compile().params["user_id_1"], 7)
            self.assertIn("reservations.reservation_status =", str(statement))
            db.execute.return_value = SimpleNamespace(one_or_none=lambda: None)
            self.assertEqual(client.get(path).status_code, 404)


class ReminderClaimTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_or_rescheduled_visit_is_skipped_and_conflicting_claim_does_not_send(self):
        visit = SimpleNamespace(reservations_date=at(15), reservation_created_at=at(0))
        db = SimpleNamespace(
            execute=AsyncMock(side_effect=[
                SimpleNamespace(one_or_none=lambda: None),
                SimpleNamespace(one_or_none=lambda: (visit, 7)),
            ]),
            scalar=AsyncMock(return_value=None),
            commit=AsyncMock(),
        )
        session = MagicMock()
        session.__aenter__.return_value = db
        now = at(14).astimezone(timezone.utc)
        with patch("app.service.appointment_reminder_service.AsyncSessionLocal", return_value=session), patch(
            "app.service.appointment_reminder_service.datetime",
        ) as datetime_mock:
            datetime_mock.now.return_value = now
            datetime_mock.combine.side_effect = datetime.combine
            self.assertIsNone(await claim_reminder(42, at(15), "ONE_HOUR", at(15)))
            db.scalar.assert_not_awaited()
            self.assertIsNone(await claim_reminder(42, at(15), "ONE_HOUR", at(15)))
        self.assertIn("ON CONFLICT DO NOTHING", str(db.scalar.call_args.args[0]))
