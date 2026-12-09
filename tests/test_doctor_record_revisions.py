import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock
from fastapi import HTTPException
from pydantic import ValidationError
from app.schema.doctor_record_schema import DoctorRecordCorrectionDTO, RiskReviewUpdateDTO
from app.config.record_snapshots import record_snapshot, snapshot_changes
from app.service.doctor_record_service import DoctorRecordService


def payload(**changes):
    return dict(submission_key=str(uuid4()), expected_record_version=1, correction_reason="입력 오류 정정", visit_date="2026-10-01",
        title="검진", notes="", test_results="", feature_schema_version="draft-v1", features={"parity": 0}) | changes


class RevisionTests(unittest.IsolatedAsyncioTestCase):
    def test_reason_is_required_and_nonblank(self):
        for value in (None, "", "  "):
            with self.assertRaises(ValidationError): DoctorRecordCorrectionDTO(**payload(correction_reason=value))

    def test_owner_and_association_are_immutable(self):
        for key in ("doctor_id", "pregnancy_id", "fetus_id", "record_version", "probability"):
            with self.assertRaises(ValidationError): DoctorRecordCorrectionDTO(**(payload() | {key: 1}))

    def test_correction_inherits_feature_and_date_checks(self):
        for features in ({"target": 1}, {"parity": True}, {"parity": float("nan")}):
            with self.assertRaises(ValidationError): DoctorRecordCorrectionDTO(**payload(features=features))
        with self.assertRaises(ValidationError): DoctorRecordCorrectionDTO(**payload(visit_date=(datetime.now(timezone.utc)+timedelta(days=2)).date()))

    def test_missing_null_zero_remain_distinct_in_changes(self):
        changes=snapshot_changes({"feature_values": {"parity": 0}}, {"feature_values": {"parity": None, "temperature_c": None}})
        self.assertEqual(len(changes),2)
        parity=next(row for row in changes if row["field"].endswith("parity"))
        self.assertEqual(parity["before"],0);self.assertIsNone(parity["after"])
        missing=next(row for row in changes if row["field"].endswith("temperature_c"))
        self.assertFalse(missing["before_present"]);self.assertTrue(missing["after_present"])

    def test_timezone_representation_is_not_a_date_change(self):
        changes=snapshot_changes({"visited_at":"2026-10-01T00:00:00.000000+09:00"},{"visited_at":"2026-09-30T15:00:00+00:00"})
        self.assertEqual(changes,[])

    def test_snapshot_does_not_alias_mutable_features(self):
        now=datetime.now(timezone.utc)
        row=SimpleNamespace(pren_record_title="검진",pren_record_visited_at=now,pren_record_examination_notes=None,
            pren_record_test_results=None,pren_record_private_memo=None,feature_schema_version="draft-v1",feature_values={"parity":0},fetus_id=None,
            pren_record_confirmed_due_date=None,pren_record_ehg="보존",pren_record_created_at=now)
        before=record_snapshot(row);row.feature_values["parity"]=1
        self.assertEqual(before["feature_values"]["parity"],0);self.assertEqual(before["ehg"],"보존")

    async def test_memo_is_excluded_from_shared_record_and_revision_changes(self):
        now = datetime.now(timezone.utc)
        previous = SimpleNamespace(record_version=1, snapshot={"private_memo": "이전 비공개 메모"})
        latest = SimpleNamespace(id=2, record_version=2, snapshot={"private_memo": "현재 비공개 메모"},
            reason="항목 정정", created_at=now)
        record = SimpleNamespace(id=10, pregnancy_id=20, doctor_id=30, record_version=2,
            record_updated_at=now, pren_record_visited_at=now, pren_record_title="검진",
            pren_record_examination_notes="공개 내용", pren_record_test_results="",
            pren_record_private_memo="현재 비공개 메모", feature_values={}, feature_schema_version="risk-v1")

        def rows(items):
            return SimpleNamespace(all=lambda: items)

        db = SimpleNamespace(scalar=AsyncMock(return_value=2), scalars=AsyncMock())
        service = DoctorRecordService(db)
        db.scalars.return_value = rows([])
        shared, = await service.serialize_records(None, [record])
        owned, = await service.serialize_records(30, [record])
        self.assertNotIn("private_memo", shared)
        self.assertEqual(owned["private_memo"], "현재 비공개 메모")

        db.scalars.side_effect = [rows([latest]), rows([previous]), rows([]), rows([])] * 2
        shared_history = await service._history_data(record, 1, 1)
        owner_history = await service._history_data(record, 1, 1, include_private=True)
        shared_revision, = shared_history["revisions"]
        owner_revision, = owner_history["revisions"]
        self.assertEqual(shared_revision["snapshot"], {})
        self.assertEqual(shared_revision["changes"], [])
        self.assertEqual(owner_revision["snapshot"]["private_memo"], "현재 비공개 메모")
        self.assertEqual(owner_revision["changes"][0]["field"], "private_memo")

    async def test_correction_checks_ownership_before_request_lookup(self):
        db=SimpleNamespace(scalar=AsyncMock())
        service=DoctorRecordService(db);service.owned_record=AsyncMock(side_effect=HTTPException(404))
        with self.assertRaises(HTTPException): await service.correct(1,2,3,DoctorRecordCorrectionDTO(**payload()))
        service.owned_record.assert_awaited_once_with(1,2,3,write=True);db.scalar.assert_not_called()

    async def test_old_review_cannot_be_saved_into_new_record_version(self):
        db=SimpleNamespace(scalar=AsyncMock(return_value=SimpleNamespace(record_version=2)),commit=AsyncMock())
        service=DoctorRecordService(db);service.require_care=AsyncMock()
        with self.assertRaises(HTTPException) as caught: await service.save_review(1,2,3,"MATERNAL",RiskReviewUpdateDTO(expected_version=1,expected_record_version=1))
        self.assertEqual(caught.exception.status_code,409);db.commit.assert_not_called()
