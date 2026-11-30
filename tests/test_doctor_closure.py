import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock
from pydantic import ValidationError
from fastapi import HTTPException
from app.schema.pregnancy_closure_schema import ClosureCreate, ClosureDecision
from app.service.pregnancy_closure_service import PregnancyClosureService, resulting_status, closure_fingerprint
from app.service.doctor_patient_service import KST


def payload():
    return {"submission_key": str(uuid4()), "items": [{"fetus_id": 1, "outcome": "FULLTERM", "ended_on": datetime.now(KST).date()}], "note": ""}


class ClosureTests(unittest.IsolatedAsyncioTestCase):
    def test_no_future_end_date(self):
        values = payload()
        values["items"][0]["ended_on"] = datetime.now(KST).date() + timedelta(days=1)
        with self.assertRaises(ValidationError): ClosureCreate(**values)

    def test_duplicate_fetus_rejected(self):
        values = payload(); values["items"] *= 2
        with self.assertRaises(ValidationError): ClosureCreate(**values)

    def test_unknown_outcome_rejected(self):
        values = payload(); values["items"][0]["outcome"] = "AI_HIGH_RISK"
        with self.assertRaises(ValidationError): ClosureCreate(**values)

    def test_no_owner_or_status_from_client(self):
        for key in ("doctor_id", "pregnancy_id", "status", "reviewed_by"):
            with self.assertRaises(ValidationError): ClosureCreate(**(payload() | {key: 1}))

    def test_empty_items_rejected(self):
        with self.assertRaises(ValidationError): ClosureCreate(**(payload() | {"items": []}))

    def test_decision_cannot_change_outcome(self):
        with self.assertRaises(ValidationError): ClosureDecision(decision="ACCEPT", outcome="ABORTION")

    def test_miscarriage_is_also_birth_status(self):
        self.assertEqual(resulting_status([SimpleNamespace(preg_end_request_outcome="ABORTION")]), "BIRTH")

    def test_mixed_twin_outcomes_preserved_as_birth(self):
        self.assertEqual(resulting_status([SimpleNamespace(preg_end_request_outcome="ABORTION"), SimpleNamespace(preg_end_request_outcome="PREMATUREBIRTH")]), "BIRTH")

    def test_fingerprint_is_independent_of_fetus_order(self):
        values = payload(); values["items"].append(values["items"][0] | {"fetus_id": 2})
        first = ClosureCreate(**values)
        values["items"].reverse()
        self.assertEqual(closure_fingerprint(first), closure_fingerprint(ClosureCreate(**values)))

    async def test_create_checks_link_and_active_pregnancy_before_writes(self):
        db = SimpleNamespace(scalar=AsyncMock())
        service = PregnancyClosureService(db)
        service.care.require_care = AsyncMock(side_effect=HTTPException(409))
        with self.assertRaises(HTTPException): await service.create(1, 2, ClosureCreate(**payload()))
        service.care.require_care.assert_awaited_once_with(1, 2, write=True)
        db.scalar.assert_not_called()

    async def test_mother_cannot_decide_foreign_pregnancy(self):
        db = SimpleNamespace(scalar=AsyncMock(return_value=None))
        with self.assertRaises(HTTPException) as caught:
            await PregnancyClosureService(db).decide(1, 2, 3, ClosureDecision(decision="ACCEPT"))
        self.assertEqual(caught.exception.status_code, 404)
