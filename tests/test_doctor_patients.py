import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from fastapi import HTTPException
from pydantic import ValidationError
from app.api.doctor_patient_api import approved_doctor, active_mother
from app.schema.doctor_patient_schema import CareRequestCreateDTO, CareRequestDecisionDTO
from app.service.doctor_patient_service import gestational_days, pregnancy_active, DoctorPatientService


class DoctorPatientTests(unittest.IsolatedAsyncioTestCase):
    def test_request_cannot_forge_owner_or_status(self):
        for extra in ({"user_id": 99}, {"preg_care_link_request_status": "APPROVED"}):
            with self.assertRaises(ValidationError):
                CareRequestCreateDTO(doctor_id=1, **extra)

    def test_only_review_decisions_are_accepted(self):
        with self.assertRaises(ValidationError):
            CareRequestDecisionDTO(decision="PENDING")

    async def test_unapproved_doctor_is_blocked(self):
        request = SimpleNamespace(cookies={"doctor_session": "test"})
        for status in ("PENDING", "REJECTED"):
            service = SimpleNamespace(session=AsyncMock(return_value=SimpleNamespace(verification_status=status)))
            with self.assertRaises(HTTPException) as caught:
                await approved_doctor(request, service)
            self.assertEqual(caught.exception.status_code, 403)

    async def test_other_doctor_request_is_not_found(self):
        result = SimpleNamespace(scalar_one_or_none=lambda: None)
        db = SimpleNamespace(execute=AsyncMock(return_value=result), commit=AsyncMock())
        with self.assertRaises(HTTPException) as caught:
            await DoctorPatientService(db).decide(2, 1, "APPROVED")
        self.assertEqual(caught.exception.status_code, 404)
        db.commit.assert_not_awaited()

    async def test_already_reviewed_request_is_not_changed(self):
        link = SimpleNamespace(preg_care_link_request_status="APPROVED")
        result = SimpleNamespace(scalar_one_or_none=lambda: link)
        db = SimpleNamespace(execute=AsyncMock(return_value=result), commit=AsyncMock())
        with self.assertRaises(HTTPException) as caught:
            await DoctorPatientService(db).decide(1, 1, "REJECTED")
        self.assertEqual(caught.exception.status_code, 409)
        db.commit.assert_not_awaited()

    async def test_decisions_update_connection_and_approval_time(self):
        for decision in ("APPROVED", "REJECTED"):
            with self.subTest(decision=decision):
                link = SimpleNamespace(id=8, pregnancy_id=2, preg_care_link_request_status="PENDING")
                pregnancy = SimpleNamespace(user_id=3, pregnancy_status="PREBIRTH", pregnancy_ended_on=None)
                notices = []
                background = Mock()

                async def commit():
                    background.add_task.assert_not_called()
                    for notice in notices:
                        notice.id = 50

                db = SimpleNamespace(
                    execute=AsyncMock(side_effect=[
                        SimpleNamespace(scalar_one_or_none=lambda: link),
                        SimpleNamespace(scalar_one=lambda: pregnancy),
                    ]),
                    get=AsyncMock(return_value=SimpleNamespace(user_status=True, user_deleted_at=None)),
                    add=notices.append,
                    commit=AsyncMock(side_effect=commit),
                )
                result = await DoctorPatientService(db).decide(1, 8, decision, background)
                self.assertEqual(result, {"id": 8, "status": decision})
                self.assertEqual(link.preg_care_link_status, decision == "APPROVED")
                self.assertEqual(link.preg_care_link_approved_at is not None, decision == "APPROVED")
                db.commit.assert_awaited_once()
                if decision == "APPROVED":
                    notice, = notices
                    self.assertEqual((notice.user_id, notice.notification_type, notice.link),
                                     (3, "CLINICIAN_CONNECTED", "/my#care-team"))
                    self.assertEqual(background.add_task.call_args.args[1:3], (3, 50))
                else:
                    self.assertEqual(notices, [])
                    background.add_task.assert_not_called()

    def test_gestational_age_uses_korean_calendar_day(self):
        now = datetime(2026, 11, 28, 0, 30, tzinfo=timezone(timedelta(hours=9)))
        pregnancy = SimpleNamespace(pregnancy_due_date=now + timedelta(days=80))
        self.assertEqual(gestational_days(pregnancy, now), 200)

    def test_reference_date_fallback(self):
        now = datetime(2026, 11, 28, tzinfo=timezone.utc)
        pregnancy = SimpleNamespace(pregnancy_due_date=None, pregnancy_gestational_reference=now - timedelta(days=148), pregnancy_gestational_weeks=20)
        self.assertEqual(gestational_days(pregnancy, now), 148)

    def test_entered_weeks_grow_from_entry_date_without_double_counting(self):
        now = datetime(2026, 11, 29, 12, tzinfo=timezone(timedelta(hours=9)))
        pregnancy = SimpleNamespace(pregnancy_due_date=None, pregnancy_gestational_reference=datetime(2026, 5, 14, tzinfo=timezone.utc),
            pregnancy_gestational_weeks=20, pregnancy_gestational_days=2, pregnancy_weeks_updated_at=None,
            pregnancy_created_at=datetime(2026, 11, 19, 3, tzinfo=timezone(timedelta(hours=9))))
        self.assertEqual(gestational_days(pregnancy, now), 152)

    def test_ended_pregnancy_is_not_active(self):
        self.assertFalse(pregnancy_active(SimpleNamespace(pregnancy_status="BIRTH", pregnancy_ended_on=None)))
        self.assertFalse(pregnancy_active(SimpleNamespace(pregnancy_status="PREBIRTH", pregnancy_ended_on=datetime.now(timezone.utc))))

    async def test_logged_out_mother_token_is_blocked(self):
        auth = SimpleNamespace(is_blacklisted_token=AsyncMock(return_value=True))
        db = SimpleNamespace(get=AsyncMock())
        for request in (
            SimpleNamespace(headers={}, cookies={"access_token": "revoked"}),
            SimpleNamespace(headers={"Authorization": "Bearer revoked"}, cookies={}),
        ):
            with self.assertRaises(HTTPException) as caught:
                await active_mother(request, SimpleNamespace(id=1), db, auth)
            self.assertEqual(caught.exception.status_code, 401)
            self.assertEqual(auth.is_blacklisted_token.call_args.args, ("revoked",))
        db.get.assert_not_awaited()

    async def test_inactive_mother_is_blocked(self):
        auth = SimpleNamespace(is_blacklisted_token=AsyncMock(return_value=False))
        db = SimpleNamespace(get=AsyncMock(return_value=SimpleNamespace(user_status=False, user_deleted_at=None)))
        with self.assertRaises(HTTPException) as caught:
            await active_mother(SimpleNamespace(headers={}, cookies={"access_token": "test"}), SimpleNamespace(id=1), db, auth)
        self.assertEqual(caught.exception.status_code, 403)

    async def test_cannot_cancel_another_mothers_request(self):
        db = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(scalar_one_or_none=lambda: None)), commit=AsyncMock())
        with self.assertRaises(HTTPException) as caught:
            await DoctorPatientService(db).cancel_request(2, 1, 1)
        self.assertEqual(caught.exception.status_code, 404)
        db.commit.assert_not_awaited()

    async def test_processed_request_cannot_be_cancelled(self):
        for status in ("APPROVED", "REJECTED", "CANCELLED", "REVOKED"):
            row = SimpleNamespace(preg_care_link_request_status=status)
            db = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(scalar_one_or_none=lambda: row)), commit=AsyncMock())
            with self.assertRaises(HTTPException) as caught:
                await DoctorPatientService(db).cancel_request(1, 1, 1)
            self.assertEqual(caught.exception.status_code, 409)
            db.commit.assert_not_awaited()
