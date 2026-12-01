import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4
from fastapi import HTTPException
from pydantic import ValidationError
from app.schema.doctor_appointment_schema import AppointmentCreate, AppointmentUpdate, AppointmentCancel
from app.service.doctor_appointment_service import DoctorAppointmentService, fingerprint, require_future


def values(**changes):
    return {"submission_key": str(uuid4()), "scheduled_at": datetime.now(timezone.utc) + timedelta(days=1), "title": "검진", "memo": ""} | changes


class AppointmentTests(unittest.IsolatedAsyncioTestCase):
    async def test_today_uses_korean_day_and_excludes_cancelled_unlinked_records(self):
        db = SimpleNamespace(scalar=AsyncMock(return_value=0),
            execute=AsyncMock(return_value=SimpleNamespace(all=lambda: [])))
        result = await DoctorAppointmentService(db).today(32)
        self.assertEqual(result["items"], [])
        query = db.execute.call_args.args[0]
        sql = str(query)
        self.assertIn("reservation_status =", sql)
        self.assertIn("preg_care_link_status IS true", sql)
        self.assertIn("users.user_deleted_at IS NULL", sql)
        bounds = sorted(value for value in query.compile().params.values() if isinstance(value, datetime))
        self.assertEqual(len(bounds), 2)
        self.assertEqual(bounds[0].hour, 0)
        self.assertEqual(bounds[0].utcoffset(), timedelta(hours=9))
        self.assertEqual(bounds[1] - bounds[0], timedelta(days=1))

    def test_aware_date_required(self):
        with self.assertRaises(ValidationError):
            AppointmentCreate(**values(scheduled_at="2026-12-01T09:00"))

    def test_owner_and_status_cannot_be_supplied(self):
        for key in ("doctor_id", "pregnancy_id", "status", "version"):
            with self.assertRaises(ValidationError):
                AppointmentCreate(**(values() | {key: 1}))

    def test_valid_trimmed_text(self):
        self.assertEqual(AppointmentCreate(**values(title=" 검진 ")).title, "검진")
        with self.assertRaises(ValidationError):
            AppointmentCreate(**values(title="  "))

    def test_past_date_rejected(self):
        with self.assertRaises(HTTPException) as caught:
            require_future(datetime.now(timezone.utc) - timedelta(seconds=1))
        self.assertEqual(caught.exception.status_code, 422)

    def test_equivalent_timezones_have_same_fingerprint(self):
        first = AppointmentCreate(**values())
        other = first.model_copy(update={"scheduled_at": first.scheduled_at.astimezone(timezone(timedelta(hours=9)))})
        self.assertEqual(fingerprint(first), fingerprint(other))

    def test_version_must_be_positive(self):
        with self.assertRaises(ValidationError):
            AppointmentCancel(expected_version=0)

    async def test_change_always_checks_care_before_reservation(self):
        db = SimpleNamespace(scalar=AsyncMock())
        service = DoctorAppointmentService(db)
        service.care.require_care = AsyncMock(side_effect=HTTPException(404))
        with self.assertRaises(HTTPException):
            await service.change(1, 2, 3, AppointmentCancel(expected_version=1), True)
        service.care.require_care.assert_awaited_once_with(1, 2, write=True)
        db.scalar.assert_not_called()

    async def test_stale_version_does_not_write(self):
        db = SimpleNamespace(scalar=AsyncMock(return_value=SimpleNamespace(reservation_version=2)), commit=AsyncMock())
        service = DoctorAppointmentService(db)
        service.care.require_care = AsyncMock()
        with self.assertRaises(HTTPException) as caught:
            await service.change(1, 2, 3, AppointmentCancel(expected_version=1), True)
        self.assertEqual(caught.exception.status_code, 409)
        db.commit.assert_not_called()

    async def test_cancelled_cannot_be_changed(self):
        db = SimpleNamespace(scalar=AsyncMock(return_value=SimpleNamespace(reservation_version=1, reservation_status="CANCELLED")), commit=AsyncMock())
        service = DoctorAppointmentService(db)
        service.care.require_care = AsyncMock()
        with self.assertRaises(HTTPException) as caught:
            await service.change(1, 2, 3, AppointmentCancel(expected_version=1), True)
        self.assertEqual(caught.exception.status_code, 409)
        db.commit.assert_not_called()

    async def test_missing_or_foreign_appointment_is_not_found(self):
        db = SimpleNamespace(scalar=AsyncMock(return_value=None))
        service = DoctorAppointmentService(db)
        service.care.require_care = AsyncMock()
        with self.assertRaises(HTTPException) as caught:
            await service.change(1, 2, 999, AppointmentCancel(expected_version=1), True)
        self.assertEqual(caught.exception.status_code, 404)
