"""증상 기록(오늘) 권한·검증·하루 한 건 upsert 검사. 실회원 데이터는 쓰지 않습니다."""
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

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
        self.repo.find_readable_pregnancy = self.repo.find_owned_pregnancy
        self.service = SymptomService(self.repo)

    async def test_other_users_pregnancy_is_404(self):
        self.repo.find_readable_pregnancy.return_value = None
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

    async def test_past_date_updates_existing_record_only(self):
        yesterday = (datetime.now(KST) - timedelta(days=1)).date()
        self.repo.find_record_between.return_value = record(preg_record_date=datetime.now(KST) - timedelta(days=1))
        await self.service.save_today(7, 11, SymptomTodaySaveDTO(**payload(record_date=yesterday)))
        self.repo.update_record.assert_awaited_once()
        self.repo.add_record.assert_not_awaited()

    async def test_past_date_without_record_is_404(self):
        yesterday = (datetime.now(KST) - timedelta(days=1)).date()
        with self.assertRaises(HTTPException) as error:
            await self.service.save_today(7, 11, SymptomTodaySaveDTO(**payload(record_date=yesterday)))
        self.assertEqual(error.exception.status_code, 404)
        self.repo.add_record.assert_not_awaited()

    async def test_future_date_is_400(self):
        tomorrow = (datetime.now(KST) + timedelta(days=1)).date()
        with self.assertRaises(HTTPException) as error:
            await self.service.save_today(7, 11, SymptomTodaySaveDTO(**payload(record_date=tomorrow)))
        self.assertEqual(error.exception.status_code, 400)

    async def test_ended_pregnancy_is_read_only(self):
        self.repo.find_owned_pregnancy.return_value = SimpleNamespace(
            id=11, user_id=7, pregnancy_status="BIRTH", pregnancy_ended_on=datetime.now(KST))
        with self.assertRaises(HTTPException) as error:
            await self.service.save_today(7, 11, SymptomTodaySaveDTO(**payload()))
        self.assertEqual(error.exception.status_code, 409)
        self.assertFalse((await self.service.get_today(7, 11)).writable)


class SymptomDetailRecentCountTests(unittest.IsolatedAsyncioTestCase):
    """상세의 반복 증상 안내 횟수는 열어 본 기록과 무관하게 "오늘 포함 최근 7일" 전체로 센다."""

    def build(self, today, days):
        """today=(월,일), days={(월,일): [증상...]}. 기록 id 는 1부터 날짜순으로 붙는다."""
        class FrozenDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, today[0], today[1], 15, 0, tzinfo=tz or KST)

        self.records, self.types = {}, {}
        for number, (key, symptoms) in enumerate(sorted(days.items()), start=1):
            self.records[number] = record(id=number, preg_record_date=datetime(2026, key[0], key[1], 9, 0, tzinfo=KST))
            self.types[number] = symptoms
        self.ids = {key: number for number, key in enumerate(sorted(days), start=1)}
        repo = SimpleNamespace(
            find_owned_pregnancy=AsyncMock(return_value=SimpleNamespace(
                id=11, user_id=7, pregnancy_status="PREBIRTH", pregnancy_ended_on=None)),
            find_record=AsyncMock(side_effect=lambda pregnancy_id, record_id: self.records.get(record_id)),
            find_records_between=AsyncMock(side_effect=lambda pregnancy_id, start, end: sorted(
                (r for r in self.records.values() if start <= r.preg_record_date < end),
                key=lambda r: r.preg_record_date)),
            find_neighbor_record=AsyncMock(return_value=None),
            find_symptom_types=AsyncMock(side_effect=lambda ids: {i: self.types.get(i, []) for i in ids}),
        )
        patcher = patch("app.service.symptom_service.datetime", FrozenDateTime)
        patcher.start()
        self.addCleanup(patcher.stop)
        return SymptomService(repo)

    async def count(self, service, day):
        top = (await service.get_detail(7, 11, self.ids[day])).week_top_symptom
        return top.type.value, top.count

    async def test_every_record_in_window_shows_same_count(self):
        service = self.build((12, 7), {(12, 5): ["ABDOMINAL_PAIN"], (12, 6): ["ABDOMINAL_PAIN", "HEADACHE"], (12, 7): ["ABDOMINAL_PAIN"]})
        for day in ((12, 5), (12, 6), (12, 7)):
            self.assertEqual(await self.count(service, day), ("ABDOMINAL_PAIN", 3))

    async def test_two_and_one_day_counts(self):
        two = self.build((12, 7), {(12, 6): ["ABDOMINAL_PAIN"], (12, 7): ["ABDOMINAL_PAIN"]})
        self.assertEqual(await self.count(two, (12, 6)), ("ABDOMINAL_PAIN", 2))
        self.assertEqual(await self.count(two, (12, 7)), ("ABDOMINAL_PAIN", 2))
        one = self.build((12, 7), {(12, 7): ["ABDOMINAL_PAIN"]})
        self.assertEqual(await self.count(one, (12, 7)), ("ABDOMINAL_PAIN", 1))

    async def test_records_outside_window_are_excluded(self):
        service = self.build((12, 7), {(11, 30): ["ABDOMINAL_PAIN"], (12, 1): ["ABDOMINAL_PAIN"], (12, 7): ["ABDOMINAL_PAIN"]})
        self.assertEqual(await self.count(service, (12, 7)), ("ABDOMINAL_PAIN", 2))  # 11/30 은 제외, 12/1~12/7 만 집계

    async def test_other_symptoms_on_same_day_do_not_inflate_count(self):
        service = self.build((12, 7), {(12, 6): ["ABDOMINAL_PAIN", "HEADACHE", "EDEMA"], (12, 7): ["HEADACHE"]})
        self.assertEqual(await self.count(service, (12, 6)), ("HEADACHE", 2))
        self.assertEqual(await self.count(service, (12, 7)), ("HEADACHE", 2))

    async def test_window_crosses_month_boundary(self):
        service = self.build((12, 2), {(11, 25): ["ABDOMINAL_PAIN"], (11, 30): ["ABDOMINAL_PAIN"], (12, 2): ["ABDOMINAL_PAIN"]})
        self.assertEqual(await self.count(service, (12, 2)), ("ABDOMINAL_PAIN", 2))  # 11/26~12/2, 11/25 는 제외

    async def test_week_strip_still_follows_opened_record_date(self):
        service = self.build((12, 7), {(12, 4): ["ABDOMINAL_PAIN"], (12, 7): ["ABDOMINAL_PAIN"]})
        detail = await service.get_detail(7, 11, self.ids[(12, 4)])
        self.assertEqual((detail.week[0].date.isoformat(), detail.week[6].date.isoformat()), ("2026-11-28", "2026-12-04"))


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
