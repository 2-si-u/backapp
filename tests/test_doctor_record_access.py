import unittest
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4
from fastapi import HTTPException
from pydantic import ValidationError
from app.schema.clinical_record_access_schema import AccessRequestCreate,AccessDecision
from app.service.clinical_record_access_service import ClinicalRecordAccessService,masked_name,effective_status


class RecordAccessTests(unittest.IsolatedAsyncioTestCase):
    def test_purpose_required(self):
        with self.assertRaises(ValidationError): AccessRequestCreate(submission_key=uuid4(),purpose=" ")

    def test_caller_cannot_choose_recipient_or_scope(self):
        for key in ("doctor_id","status","scope_version","expires_at"):
            with self.assertRaises(ValidationError): AccessRequestCreate(**({"submission_key":uuid4(),"purpose":"진료 중 과거 기록 확인"}|{key:1}))

    def test_only_defined_durations_accepted(self):
        with self.assertRaises(ValidationError): AccessDecision(decision="APPROVED",duration_days=365)

    def test_decision_cannot_replace_owner(self):
        with self.assertRaises(ValidationError): AccessDecision(decision="APPROVED",user_id=99)

    def test_search_name_masking(self):
        self.assertEqual(masked_name("김서연"),"김*연")
        self.assertEqual(masked_name("오준승"),"오*승")
        self.assertEqual(masked_name("이름"),"이*")
        self.assertEqual(masked_name("김"),"*")

    def test_expired_or_missing_expiry_never_allows_access(self):
        for expiry in (None,datetime.now(timezone.utc)-timedelta(seconds=1)):
            self.assertEqual(effective_status(SimpleNamespace(status="APPROVED",expires_at=expiry)),"EXPIRED")

    async def test_default_and_status_filtered_counts_include_unconnected_pregnancies(self):
        for query, status in (("", None), ("", "ended"), ("김서연", "active")):
            with self.subTest(query=query, status=status):
                db = SimpleNamespace(scalar=AsyncMock(return_value=0), execute=AsyncMock())
                result = await ClinicalRecordAccessService(db).directory(1, query, 1, 10, status)
                self.assertEqual(result, {"items": [], "total": 0, "page": 1, "page_size": 10})
                sql = str(db.scalar.call_args.args[0])
                self.assertNotIn("pregnancy_care_links", sql)
                self.assertNotIn("clinical_record_access", sql)
                self.assertIn("users.user_deleted_at IS NULL", sql)
                if status:
                    self.assertIn("pregnancies.pregnancy_status", sql)
                    self.assertIn("pregnancies.pregnancy_ended_on", sql)
                db.execute.assert_not_awaited()

    async def test_unconnected_search_result_shows_status_without_record_access(self):
        now = datetime.now(timezone.utc)
        pregnancy = SimpleNamespace(id=2, pregnancy_status="PREBIRTH", pregnancy_ended_on=None,
            pregnancy_due_date=now+timedelta(days=140))
        row = (pregnancy, "김서연", False, None, 0)
        db = SimpleNamespace(
            scalar=AsyncMock(return_value=1),
            execute=AsyncMock(return_value=SimpleNamespace(all=lambda: [row])),
            scalars=AsyncMock(return_value=SimpleNamespace(all=lambda: [])),
        )
        result = await ClinicalRecordAccessService(db).directory(1, "김서연", 1, 10)
        item = result["items"][0]
        self.assertEqual(item["mother_name"], "김서연")
        self.assertEqual(item["pregnancy_id"], 2)
        self.assertEqual(item["pregnancy_status"], "active")
        self.assertFalse(item["managed"])
        self.assertIsNone(item["access"])
        self.assertEqual(item["record_count"], 0)
        self.assertEqual(item["baby_names"], [])
        self.assertIsNone(item["last_visited_at"])
        count = db.scalar.call_args.args[0]
        self.assertIn("users.user_name =", str(count))
        self.assertNotIn("clinical_record_access", str(count))

    async def test_detail_checks_active_pregnancy_before_record_lookup(self):
        db=SimpleNamespace(scalar=AsyncMock())
        service=ClinicalRecordAccessService(db);service._require_access=AsyncMock(side_effect=HTTPException(404))
        with self.assertRaises(HTTPException): await service.detail(1,2,3)
        db.scalar.assert_not_called()

    async def test_records_checks_active_pregnancy_before_counting(self):
        db=SimpleNamespace(scalar=AsyncMock())
        service=ClinicalRecordAccessService(db);service._require_access=AsyncMock(side_effect=HTTPException(404))
        with self.assertRaises(HTTPException): await service.records(1,2,1,20)
        db.scalar.assert_not_called()

    async def test_read_access_checks_active_mother_without_grants_or_care_links(self):
        pregnancy = SimpleNamespace(id=2)
        db = SimpleNamespace(scalar=AsyncMock(return_value=pregnancy))
        result = await ClinicalRecordAccessService(db)._require_access(1, 2)
        self.assertIs(result, pregnancy)
        sql = str(db.scalar.call_args.args[0])
        self.assertNotIn("clinical_record_access", sql)
        self.assertNotIn("pregnancy_care_links", sql)
        self.assertIn("users.user_status IS true", sql)
        self.assertIn("users.user_deleted_at IS NULL", sql)

    async def test_unavailable_pregnancy_cannot_be_read(self):
        db = SimpleNamespace(scalar=AsyncMock(return_value=None))
        with self.assertRaises(HTTPException) as raised:
            await ClinicalRecordAccessService(db)._require_access(1, 2)
        self.assertEqual(raised.exception.status_code, 404)
