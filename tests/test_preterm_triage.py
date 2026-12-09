import unittest
from datetime import date

from app.service.preterm_triage_service import evaluate

DAY = date(2026, 12, 1)


def run(**changes):
    values = dict(gest_weeks=30, prior_preterm=0, fetus_count=1, blood_pressure=None, diary=[])
    values.update(changes)
    return evaluate(**values)["level"]


class PretermTriageTests(unittest.TestCase):
    def test_no_input_is_no_signal(self):
        self.assertEqual(run(), "NO_SIGNAL")

    def test_fetal_movement_is_urgent(self):
        self.assertEqual(run(diary=[(DAY, {"FETAL_MOVEMENT_CHANGE"})]), "URGENT")

    def test_pain_pair_needs_same_day(self):
        self.assertEqual(run(diary=[(DAY, {"ABDOMINAL_PAIN", "BACK_PAIN"})]), "SAME_DAY")
        self.assertEqual(run(diary=[(DAY, {"ABDOMINAL_PAIN"}), (date(2026, 12, 2), {"BACK_PAIN"})]), "NEXT_VISIT")

    def test_blood_pressure(self):
        self.assertEqual(run(blood_pressure=(DAY, 140, None)), "SAME_DAY")
        self.assertEqual(run(blood_pressure=(DAY, None, 110)), "URGENT")
        self.assertEqual(run(blood_pressure=(DAY, 145, 80), diary=[(DAY, {"EDEMA"})]), "URGENT")

    def test_history_only_before_37_weeks(self):
        self.assertEqual(run(prior_preterm=1), "NEXT_VISIT")
        self.assertEqual(run(fetus_count=2), "NEXT_VISIT")
        self.assertEqual(run(gest_weeks=37, prior_preterm=1, fetus_count=2), "NO_SIGNAL")


if __name__ == "__main__":
    unittest.main()
