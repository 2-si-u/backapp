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

    async def test_empty_search_is_not_a_full_directory_query(self):
        db=SimpleNamespace(scalar=AsyncMock(),execute=AsyncMock())
        result=await ClinicalRecordAccessService(db).directory(1,"",1,20)
        self.assertEqual(result["items"],[]);db.execute.assert_not_called();db.scalar.assert_not_called()

    async def test_detail_requires_grant_before_record_lookup(self):
        db=SimpleNamespace(scalar=AsyncMock())
        service=ClinicalRecordAccessService(db);service._require_access=AsyncMock(side_effect=HTTPException(404))
        with self.assertRaises(HTTPException): await service.detail(1,2,3)
        db.scalar.assert_not_called()

    async def test_records_require_grant_before_counting(self):
        db=SimpleNamespace(scalar=AsyncMock())
        service=ClinicalRecordAccessService(db);service._require_access=AsyncMock(side_effect=HTTPException(404))
        with self.assertRaises(HTTPException): await service.records(1,2,1,20)
        db.scalar.assert_not_called()
