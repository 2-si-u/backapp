import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.model.pregnancy_baseline_model import PregnancyBaseline
from app.service.doctor_patient_service import KST
from app.service.preterm_prediction_service import MODEL, attach_predictions, predict


class PretermPredictionTests(unittest.TestCase):
    def test_missing_values_contribute_nothing(self):
        probability, items, missing = predict({})
        self.assertEqual(items, [])
        self.assertEqual(set(missing), set(MODEL["features"]))
        self.assertTrue(0 < probability < 1)

    def test_direction_matches_contribution(self):
        low = predict({"parity": 0})
        high = predict({"parity": 5})
        self.assertGreater(high[0], low[0])
        self.assertEqual(high[1][0]["direction"], "increase")
        self.assertEqual(low[1][0]["direction"], "decrease")


class PretermRecordLookupTests(unittest.IsolatedAsyncioTestCase):
    async def test_lookup_preserves_current_model_result_and_skips_legacy_queries(self):
        db = SimpleNamespace(get=AsyncMock(), scalar=AsyncMock(), execute=AsyncMock())
        record = {"feature_schema_version": "risk-v1", "predictions": [
            {"risk_kind": "PRETERM", "status": "SUCCEEDED", "probability": 0.14},
        ]}
        result = await attach_predictions(db, SimpleNamespace(id=3), [record])
        self.assertEqual(result[0]["predictions"][0]["probability"], 0.14)
        db.get.assert_not_awaited()
        db.scalar.assert_not_awaited()
        db.execute.assert_not_awaited()

    async def test_legacy_lookup_reads_prior_births_from_pregnancy_baseline(self):
        now = datetime.now(KST)
        pregnancy = SimpleNamespace(id=3, pregnancy_gestational_reference=now - timedelta(weeks=20))
        profile = PregnancyBaseline(pregnancy_id=3, previous_births=2, previous_preterm_births=1)
        db = SimpleNamespace(get=AsyncMock(return_value=profile), scalar=AsyncMock(return_value=1),
                             execute=AsyncMock(return_value=SimpleNamespace(all=lambda: [])))
        legacy = {"id": 1, "visited_at": now.isoformat(), "feature_values": {"maternal_weight_kg": 60},
                  "feature_schema_version": "draft-v1",
                  "predictions": [{"risk_kind": "PRETERM", "status": "NOT_CONFIGURED"}]}
        current_run = {"risk_kind": "PRETERM", "status": "INSUFFICIENT_DATA"}
        current = {"id": 2, "visited_at": now.isoformat(), "feature_schema_version": "risk-v1",
                   "predictions": [current_run]}
        with patch("app.service.preterm_prediction_service.score", return_value=(0.21, [], [], "legacy-test", 0.12, 0.64)) as score:
            returned = await attach_predictions(db, pregnancy, [legacy, current])
        db.get.assert_awaited_once_with(PregnancyBaseline, 3)
        inputs = score.call_args.args[0]
        self.assertEqual(inputs["parity"], 2)
        self.assertEqual(inputs["prior_preterm"], 1.0)
        self.assertEqual(returned[0]["predictions"][0]["probability"], 0.21)
        self.assertEqual(returned[1]["predictions"][0]["status"], "INSUFFICIENT_DATA")


if __name__ == "__main__":
    unittest.main()
