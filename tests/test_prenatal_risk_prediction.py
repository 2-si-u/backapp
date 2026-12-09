import json
import unittest
from datetime import date, datetime, time, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.config.risk_features import FEATURE_SCHEMA_VERSION
from app.model.pregnancy_baseline_model import PregnancyBaseline
from app.model.risk_analysis_model import RiskPredictionRun
from app.service.doctor_patient_service import KST
from app.service.doctor_record_service import DoctorRecordService
from app.service.maternal_prenatal_record_service import record_measurements
from app.service.risk_prediction_service import predict_visit, preterm_probability


REFERENCE = date(2026, 4, 1)
VISIT = REFERENCE + timedelta(days=140)
BIRTH = date(1996, 6, 15)
PREGNANCY = SimpleNamespace(
    user_id=7,
    pregnancy_gestational_reference=REFERENCE,
    pregnancy_created_at=REFERENCE + timedelta(days=40),
)
PREGNANCY_HISTORY = {"previous_births": 1, "previous_preterm_births": 0, "previous_miscarriages": 1}
MEASUREMENTS = {
    "maternal_weight_kg": 62.4,
    "systolic_bp_mmhg": 118,
    "diastolic_bp_mmhg": 76,
    "temperature_c": 36.6,
    "heart_rate_bpm": 80,
    "hba1c_percent": 5.6,
    "fasting_glucose_mg_dl": 90,
}


class PrenatalRiskPredictionTests(unittest.IsolatedAsyncioTestCase):
    def test_loads_both_weights_and_uses_previous_measurements(self):
        earlier = [
            (VISIT - timedelta(days=56), {"maternal_weight_kg": 55}),
            (VISIT - timedelta(days=28), {"height_cm": 165, "maternal_weight_kg": 60}),
            (VISIT - timedelta(days=14), {"maternal_weight_kg": 61}),
        ]
        results = predict_visit(PREGNANCY, BIRTH, VISIT, MEASUREMENTS, earlier, {"height_cm": 165}, PREGNANCY_HISTORY)
        maternal, preterm = results["MATERNAL"], results["PRETERM"]
        self.assertEqual([maternal["status"], preterm["status"]], ["SUCCEEDED", "SUCCEEDED"])
        self.assertAlmostEqual(maternal["input_snapshot"]["bmi_kg_m2"], 62.4 / 1.65**2)
        self.assertNotIn("probability", maternal)
        self.assertEqual(preterm["input_snapshot"]["이전검진횟수"], 2)
        self.assertAlmostEqual(preterm["input_snapshot"]["주당변화_체중_lb"], (62.4 - 61) / 0.45359237 / 2)
        self.assertEqual(preterm["input_snapshot"]["이전출산력_원본코드_방문블록기본정보"], 1)
        self.assertEqual(preterm["input_snapshot"]["이전조산_횟수"], 0)
        self.assertIsNone(preterm["input_snapshot"]["소변_알부민_원본코드"])
        self.assertIsNone(preterm["input_snapshot"]["이전임신_횟수"])
        self.assertIsNone(preterm["input_snapshot"]["이전생존출생_횟수"])
        weeks = preterm["result_payload"]["predicted_delivery_weeks"]
        self.assertAlmostEqual(preterm["probability"], preterm_probability(weeks))
        json.dumps(results["PRETERM"]["input_snapshot"], allow_nan=False)

    def test_missing_maternal_and_outside_training_window(self):
        results = predict_visit(PREGNANCY, BIRTH, REFERENCE + timedelta(days=90), MEASUREMENTS, [], {}, PREGNANCY_HISTORY)
        self.assertIn("산모 키", results["MATERNAL"]["result_payload"]["missing"])
        self.assertIn("학습 범위", results["PRETERM"]["result_payload"]["reason"])
        self.assertTrue(all(run["status"] == "INSUFFICIENT_DATA" for run in results.values()))

    async def test_saves_both_results_for_current_record_revision(self):
        rows = []
        profile = PregnancyBaseline(pregnancy_id=3, **PREGNANCY_HISTORY,
            registered_values={"height_cm": 165}, clinical_values={})
        db = SimpleNamespace(
            get=AsyncMock(side_effect=[SimpleNamespace(user_birth=BIRTH), profile]),
            execute=AsyncMock(return_value=SimpleNamespace(all=lambda: [])),
            add=rows.append,
        )
        record = SimpleNamespace(
            id=12, pregnancy_id=3, doctor_id=8, record_version=2,
            feature_schema_version=FEATURE_SCHEMA_VERSION,
            pren_record_visited_at=datetime.combine(VISIT, time.min, tzinfo=KST),
            feature_values=MEASUREMENTS | {"height_cm": 165},
        )
        status = await DoctorRecordService(db).save_prediction_runs(record, PREGNANCY)
        self.assertEqual(status, "SUCCEEDED")
        saved = [row for row in rows if isinstance(row, RiskPredictionRun)]
        self.assertCountEqual([row.risk_kind for row in saved], ["MATERNAL", "PRETERM"])
        self.assertTrue(all(row.record_version == 2 and row.prenatal_record_id == 12 for row in saved))

    async def test_recalculate_backdated_record_uses_shared_height_without_changing_review(self):
        rows = []
        profile = PregnancyBaseline(pregnancy_id=3, **PREGNANCY_HISTORY,
            registered_values={"height_cm": 165}, clinical_values={})
        db = SimpleNamespace(
            get=AsyncMock(side_effect=[PREGNANCY, SimpleNamespace(user_birth=BIRTH), profile]),
            execute=AsyncMock(return_value=SimpleNamespace(all=lambda: [])),
            scalars=AsyncMock(return_value=SimpleNamespace(all=lambda: [])),
            commit=AsyncMock(),
            add=rows.append,
        )
        record = SimpleNamespace(
            id=12, pregnancy_id=3, doctor_id=8, record_version=1,
            feature_schema_version=FEATURE_SCHEMA_VERSION,
            pren_record_visited_at=datetime.combine(VISIT, time.min, tzinfo=KST),
            feature_values=MEASUREMENTS,
        )
        service = DoctorRecordService(db)
        service.owned_record = AsyncMock(return_value=record)
        saved = await service.recalculate(8, 3, 12)
        self.assertEqual(saved["prediction_status"], "SUCCEEDED")
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(isinstance(run, RiskPredictionRun) for run in rows))
        maternal = next(run for run in rows if run.risk_kind == "MATERNAL")
        self.assertAlmostEqual(maternal.input_snapshot["bmi_kg_m2"], 62.4 / 1.65**2)
        self.assertNotIn("height_cm", record.feature_values)

        db.get.side_effect = [PREGNANCY, SimpleNamespace(user_birth=BIRTH), profile]
        db.scalars.return_value = SimpleNamespace(all=lambda: rows[:])
        await service.recalculate(8, 3, 12)
        self.assertEqual(len(rows), 2)

    async def test_exam_baseline_gets_values_and_history_without_querying_exams(self):
        profile = PregnancyBaseline(pregnancy_id=3, **PREGNANCY_HISTORY,
            registered_values={"height_cm": 164, "prepregnancy_weight_kg": 59},
            clinical_values={"height_cm": 166, "previous_pregnancies": 2, "previous_live_births": 2})
        db = SimpleNamespace(get=AsyncMock(return_value=profile), execute=AsyncMock())
        service = DoctorRecordService(db)
        service.require_care = AsyncMock(return_value=PREGNANCY)
        result = await service.exam_baseline(8, 3)
        service.require_care.assert_awaited_once_with(8, 3)
        db.get.assert_awaited_once_with(PregnancyBaseline, 3)
        db.execute.assert_not_awaited()
        self.assertEqual(result["values"], profile.effective_values())
        self.assertEqual(result["value_sources"], {
            "height_cm": "CLINICIAN_BASELINE",
            "previous_pregnancies": "CLINICIAN_BASELINE",
            "prepregnancy_weight_kg": "MATERNAL_REGISTRATION",
            "previous_live_births": "CLINICIAN_BASELINE",
        })
        self.assertEqual(result["pregnancy_history"], PREGNANCY_HISTORY)

    async def test_exam_updates_shared_baseline_and_preserves_registration(self):
        profile = PregnancyBaseline(pregnancy_id=3, **PREGNANCY_HISTORY,
            registered_values={"height_cm": 164, "prepregnancy_weight_kg": 55}, clinical_values={})
        rows = []
        db = SimpleNamespace(
            get=AsyncMock(side_effect=[SimpleNamespace(user_birth=BIRTH), profile]),
            execute=AsyncMock(return_value=SimpleNamespace(all=lambda: [])),
            scalar=AsyncMock(),
            add=rows.append,
        )
        record = SimpleNamespace(
            id=12, pregnancy_id=3, doctor_id=8, record_version=1,
            feature_schema_version=FEATURE_SCHEMA_VERSION,
            pren_record_visited_at=datetime.combine(VISIT, time.min, tzinfo=KST),
            feature_values=MEASUREMENTS | {"height_cm": 166, "previous_live_births": 0},
        )
        service = DoctorRecordService(db)
        await service.save_prediction_runs(record, PREGNANCY, baseline_changes=record.feature_values)
        self.assertEqual(profile.registered_values, {"height_cm": 164, "prepregnancy_weight_kg": 55})
        self.assertEqual(profile.clinical_values, {"height_cm": 166, "previous_live_births": 0})
        db.scalar.assert_not_awaited()
        run = next(row for row in rows if isinstance(row, RiskPredictionRun) and row.risk_kind == "MATERNAL")
        self.assertAlmostEqual(run.input_snapshot["bmi_kg_m2"], 62.4 / 1.66**2)

    def test_patient_measurements_hide_baseline_and_predictions(self):
        rows = record_measurements(MEASUREMENTS | {
            "height_cm": 165, "previous_pregnancies": 1, "predicted_delivery_weeks": 39, "bmi_kg_m2": 23,
        })
        self.assertCountEqual([row.key for row in rows], [
            "blood_pressure", "maternal_weight_kg", "temperature_c", "heart_rate_bpm",
            "hba1c_percent", "fasting_glucose_mg_dl",
        ])
