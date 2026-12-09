import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.doctor_patient_api import active_mother
from app.api.prenatal_record_api import router
from app.infrastructure.postgresql import get_postgresql_db
from app.service.maternal_prenatal_record_service import record_measurements


class MaternalPrenatalRecordsTests(unittest.TestCase):
    def setUp(self):
        self.db = SimpleNamespace(scalar=AsyncMock(), execute=AsyncMock())
        app = FastAPI()
        app.include_router(router, prefix="/prenatal-records")
        app.dependency_overrides[active_mother] = lambda: SimpleNamespace(id=7)
        app.dependency_overrides[get_postgresql_db] = lambda: self.db
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_other_members_pregnancy_does_not_query_records(self):
        self.db.scalar.return_value = None
        for tail in ("", "/2"):
            result = self.client.get("/prenatal-records/pregnancies/20" + tail)
            self.assertEqual(result.status_code, 404)
        self.db.execute.assert_not_awaited()
        ownership = self.db.scalar.call_args.args[0].compile().params
        self.assertEqual((ownership["id_1"], ownership["user_id_1"], ownership["user_id_2"]), (20, 7, 7))

    def test_record_from_another_pregnancy_is_unavailable(self):
        self.db.scalar.return_value = 20
        self.db.execute.return_value = SimpleNamespace(one_or_none=lambda: None)
        result = self.client.get("/prenatal-records/pregnancies/20/2")
        self.assertEqual(result.status_code, 404)
        query = self.db.execute.call_args.args[0].compile()
        self.assertIn("prenatal_records.id =", str(query))
        self.assertCountEqual(query.params.values(), [20, 2])

    def test_detail_contains_saved_fields_and_only_same_submission_visit(self):
        next_visit = SimpleNamespace(
            reservations_about="다음 검진", reservations_date=datetime.now(timezone.utc) + timedelta(days=1),
        )
        self.db.scalar.side_effect = [20, next_visit]
        record = SimpleNamespace(
            id=2, pregnancy_id=20, doctor_id=3, submission_key="linked-submission", pren_record_title="산전 검진",
            pren_record_visited_at=datetime(2026, 12, 1, 16, tzinfo=timezone.utc),
            pren_record_examination_notes="검진 기록", pren_record_test_results="기존 공개 결과",
            pren_record_private_memo="의료진 전용 메모",
            feature_values={"maternal_weight_kg": 62.4, "systolic_bp_mmhg": 118,
                            "diastolic_bp_mmhg": 76, "private_score": 1},
        )
        doctor = SimpleNamespace(doctor_name="입력 의료진", doctor_hospital="진료 병원", doctor_profession="산부인과")
        self.db.execute.return_value = SimpleNamespace(one_or_none=lambda: (record, doctor))
        result = self.client.get("/prenatal-records/pregnancies/20/2")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers["cache-control"], "no-store")
        data = result.json()["data"]
        self.assertEqual(data["visit_date"], "2026-12-02")
        self.assertEqual([item["value"] for item in data["measurements"]], ["118 / 76", 62.4])
        self.assertEqual(data["notes"], "검진 기록\n\n기존 공개 결과")
        self.assertIsNone(data["test_results"])
        self.assertNotIn("private_memo", data)
        self.assertEqual(data["next_visit"]["title"], "다음 검진")
        criteria = self.db.scalar.call_args.args[0].compile().params
        self.assertEqual(criteria["submission_key_1"], "linked-submission")
        self.assertEqual(criteria["pregnancy_id_1"], 20)

    def test_partial_pressure_keeps_its_own_label_and_empty_values_are_omitted(self):
        values = {"systolic_bp_mmhg": 118, "maternal_weight_kg": None, "heart_rate_bpm": True}
        self.assertEqual([m.label for m in record_measurements(values)], ["수축기 혈압"])
