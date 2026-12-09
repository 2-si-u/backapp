import unittest

from app.service.preterm_prediction_service import MODEL, predict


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


if __name__ == "__main__":
    unittest.main()
