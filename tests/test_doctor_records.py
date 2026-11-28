import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock
from fastapi import HTTPException
from pydantic import ValidationError
from app.schema.doctor_record_schema import DoctorRecordCreateDTO, RiskReviewUpdateDTO
from app.service.doctor_record_service import DoctorRecordService, prediction_data


def payload(**changes):
    return dict(submission_key=str(uuid4()), visit_date="2026-10-01", title="검증용 검진",
        feature_schema_version="draft-v1", features={"maternal_age_years": 34}) | changes


class DoctorRecordTests(unittest.IsolatedAsyncioTestCase):
    def test_target_and_unknown_features_are_rejected(self):
        for key in ("risk_level", "preterm", "birth_weight", "unknown"):
            with self.assertRaises(ValidationError):
                DoctorRecordCreateDTO(**payload(features={key: 1}))

    def test_client_cannot_set_prediction_or_owner(self):
        for key in ("doctor_id", "probability", "score_0_100", "prediction_status"):
            with self.assertRaises(ValidationError):
                DoctorRecordCreateDTO(**(payload() | {key: 1}))

    def test_missing_and_zero_remain_distinct(self):
        values = DoctorRecordCreateDTO(**payload(features={"parity": 0, "maternal_weight_kg": None}))
        self.assertEqual(values.features["parity"], 0)
        self.assertIsNone(values.features["maternal_weight_kg"])
        self.assertNotIn("systolic_bp_mmhg", values.features)

    def test_invalid_numeric_values_are_rejected(self):
        for value in (True, "120", float("nan"), float("inf"), -1, 401):
            with self.assertRaises(ValidationError):
                DoctorRecordCreateDTO(**payload(features={"systolic_bp_mmhg": value}))

    def test_unconfirmed_source_codes_are_not_interpreted(self):
        with self.assertRaises(ValidationError):
            DoctorRecordCreateDTO(**payload(features={"urine_albumin_code": 0}))
        self.assertIsNone(DoctorRecordCreateDTO(**payload(features={"urine_albumin_code": None})).features["urine_albumin_code"])

    def test_future_visit_is_rejected(self):
        with self.assertRaises(ValidationError):
            DoctorRecordCreateDTO(**payload(visit_date=(datetime.now(timezone.utc) + timedelta(days=2)).date()))

    def test_unconfigured_prediction_has_no_fabricated_output(self):
        result = prediction_data(None, "MATERNAL")
        self.assertEqual(result["status"], "NOT_CONFIGURED")
        for key in ("probability", "score_0_100", "model_version", "predicted_at", "explanation"):
            self.assertIsNone(result[key])

    def test_unknown_review_actions_are_rejected(self):
        with self.assertRaises(ValidationError):
            RiskReviewUpdateDTO(expected_version=1, checked_items=["prescribe_medication"])

    async def test_unlinked_doctor_cannot_access_records(self):
        db = SimpleNamespace(scalar=AsyncMock(return_value=None))
        with self.assertRaises(HTTPException) as caught:
            await DoctorRecordService(db).require_care(1, 1)
        self.assertEqual(caught.exception.status_code, 404)

    async def test_ended_pregnancy_is_readonly(self):
        pregnancy = SimpleNamespace(user_id=1, pregnancy_status="BIRTH", pregnancy_ended_on=datetime.now(timezone.utc))
        db = SimpleNamespace(scalar=AsyncMock(side_effect=[SimpleNamespace(id=1), pregnancy]),
            get=AsyncMock(return_value=SimpleNamespace(user_status=True, user_deleted_at=None)))
        with self.assertRaises(HTTPException) as caught:
            await DoctorRecordService(db).require_care(1, 1, write=True)
        self.assertEqual(caught.exception.status_code, 409)
