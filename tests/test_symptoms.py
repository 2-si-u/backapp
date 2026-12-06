"""증상 기록(오늘) 권한·검증·하루 한 건 upsert 검사. 실회원 데이터는 쓰지 않습니다."""
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import HTTPException
from pydantic import ValidationError

from app.schema.pregnancy_symptom_schema import SymptomTodaySaveDTO
from app.service.symptom_service import SymptomService, KST


def record(**changes):
    return SimpleNamespace(**(dict(
        id=3, preg_record_date=datetime.now(KST), preg_record_memo=None, preg_record_condition="NORMAL",
        preg_record_survey_version="symptom-v1", preg_record_survey_answers='{"intensities": {"HEADACHE": 3}}',
    ) | changes))


def payload(**changes):
    return dict(condition="NORMAL", symptoms=["HEADACHE"], intensities={"HEADACHE": 3}, memo=" 메모 ") | changes


class SymptomServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.repo = SimpleNamespace(
            find_owned_pregnancy=AsyncMock(return_value=SimpleNamespace(
                id=11, user_id=7, pregnancy_status="PREBIRTH", pregnancy_ended_on=None)),
            find_record_between=AsyncMock(return_value=None),
            find_recent_records_before=AsyncMock(return_value=[]),
            find_symptom_types=AsyncMock(return_value={}),
            add_record=AsyncMock(side_effect=lambda **v: record(**v)),
            update_record=AsyncMock(side_effect=lambda r, **v: record(**v)),
            replace_symptoms=AsyncMock(),
            save=AsyncMock(),
        )
        self.repo.find_readable_pregnancy = self.repo.find_owned_pregnancy  # 읽기는 보호자도 허용하는 조회를 쓴다
        self.service = SymptomService(self.repo)

    async def test_other_users_pregnancy_is_404(self):
        self.repo.find_owned_pregnancy.return_value = None
        with self.assertRaises(HTTPException) as error:
            await self.service.get_today(99, 11)
        self.assertEqual(error.exception.status_code, 404)

    async def test_first_save_creates_record(self):
        result = await self.service.save_today(7, 11, SymptomTodaySaveDTO(**payload()))
        self.repo.add_record.assert_awaited_once()
        self.repo.update_record.assert_not_awaited()
        self.assertEqual(result.symptoms[0].intensity, 3)
        self.assertEqual(result.memo, "메모")

    async def test_second_save_same_day_updates_record(self):
        self.repo.find_record_between.return_value = record()
        await self.service.save_today(7, 11, SymptomTodaySaveDTO(**payload()))
        self.repo.update_record.assert_awaited_once()
        self.repo.add_record.assert_not_awaited()

    async def test_guardian_reads_but_is_not_writable(self):
        self.repo.find_readable_pregnancy = AsyncMock(return_value=SimpleNamespace(
            id=11, user_id=7, pregnancy_status="PREBIRTH", pregnancy_ended_on=None))
        self.repo.find_owned_pregnancy = AsyncMock(return_value=None)
        self.assertFalse((await self.service.get_today(9, 11)).writable)
        self.assertTrue((await self.service.get_today(7, 11)).writable)
        with self.assertRaises(HTTPException) as error:
            await self.service.save_today(9, 11, SymptomTodaySaveDTO(**payload()))
        self.assertEqual(error.exception.status_code, 404)
        self.repo.add_record.assert_not_awaited()

    async def test_ended_pregnancy_is_read_only(self):
        self.repo.find_owned_pregnancy.return_value = SimpleNamespace(
            id=11, user_id=7, pregnancy_status="BIRTH", pregnancy_ended_on=datetime.now(KST))
        with self.assertRaises(HTTPException) as error:
            await self.service.save_today(7, 11, SymptomTodaySaveDTO(**payload()))
        self.assertEqual(error.exception.status_code, 409)
        self.assertFalse((await self.service.get_today(7, 11)).writable)


class SymptomDTOTests(unittest.TestCase):
    def test_no_symptoms_is_allowed(self):
        dto = SymptomTodaySaveDTO(condition="GOOD", symptoms=[], intensities={})
        self.assertEqual(dto.symptoms, [])

    def test_intensity_must_match_symptoms_and_range(self):
        with self.assertRaises(ValidationError):
            SymptomTodaySaveDTO(**payload(intensities={}))
        with self.assertRaises(ValidationError):
            SymptomTodaySaveDTO(**payload(intensities={"HEADACHE": 6}))

    def test_memo_limit_300(self):
        with self.assertRaises(ValidationError):
            SymptomTodaySaveDTO(**payload(memo="가" * 301))


if __name__ == "__main__":
    unittest.main()
