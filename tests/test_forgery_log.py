import os, sys, unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, os.path.dirname(__file__))
from app.api import admin_api
from app.model.license_forgery_log_model import LicenseForgeryLog


def fake_db(existing=None):
    db = MagicMock()
    res = MagicMock(); res.scalar_one_or_none.return_value = existing
    db.execute = AsyncMock(return_value=res); db.commit = AsyncMock(); db.rollback = AsyncMock()
    return db


DOC = SimpleNamespace(id=7, doctor_submission_version=2)
AI = {"score": 0.99, "seg_max": 0.9, "level": "REVIEW", "thresholds": {"review": 0.975, "high_risk": 0.998}}


class ForgeryLogTest(unittest.IsolatedAsyncioTestCase):
    async def test_ai_then_human_fill_same_row(self):
        db = fake_db()
        await admin_api.log_forgery_ai(db, DOC, AI)
        row = db.add.call_args.args[0]
        self.assertEqual((row.doctor_id, row.submission_version, row.ai_score, row.ai_level), (7, 2, 0.99, "REVIEW"))
        self.assertEqual(row.ai_review_thr, 0.975)
        db2 = fake_db(existing=row)
        await admin_api.log_forgery_human(db2, DOC, "REJECTED", "kim")
        db2.add.assert_not_called()
        self.assertEqual((row.human_decision, row.reviewer), ("REJECTED", "kim"))
        self.assertIsNotNone(row.decided_at)

    async def test_human_without_ai_creates_row_with_empty_ai(self):
        db = fake_db()
        await admin_api.log_forgery_human(db, DOC, "APPROVED", "lee")
        row = db.add.call_args.args[0]
        self.assertIsNone(row.ai_score); self.assertEqual(row.human_decision, "APPROVED")

    async def test_save_failure_does_not_raise(self):
        db = fake_db(); db.commit.side_effect = RuntimeError("db down")
        await admin_api.log_forgery_ai(db, DOC, AI)
        db.rollback.assert_awaited()

    def test_agreement(self):
        r = LicenseForgeryLog(id=1, doctor_id=7, submission_version=1, ai_score=0.99, ai_review_thr=0.975, human_decision="REJECTED")
        self.assertTrue(admin_api.forgery_row(r)["agree"])
        r.human_decision = "APPROVED"
        self.assertFalse(admin_api.forgery_row(r)["agree"])
        r.ai_score = None
        self.assertIsNone(admin_api.forgery_row(r)["agree"])


if __name__ == "__main__":
    unittest.main()
