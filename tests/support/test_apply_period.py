"""신청 기간 해석과 필터링·변환 검사."""
import unittest
from datetime import date

from app.util.support.apply_period_util import parse_apply_period
from app.util.support.support_policy_util import classify, to_policy


class ApplyPeriodTests(unittest.TestCase):
    # 날짜 범위는 시작일·마감일로 해석한다.
    def test_date_range(self):
        for text in ("2026.01.02 ~ 2026.12.31", "2026-01-02~2026-12-31", "2026년 1월 2일(금) 부터 2026년 12월 31일"):
            self.assertEqual(parse_apply_period(text), ("PERIOD", date(2026, 1, 2), date(2026, 12, 31)), text)

    # 상시·예산 소진은 유형으로 구분한다.
    def test_words(self):
        self.assertEqual(parse_apply_period("상시신청"), ("ALWAYS", None, None))
        self.assertEqual(parse_apply_period("예산 소진 시까지"), ("UNTIL_BUDGET", None, None))

    # 애매하거나 잘못된 값은 날짜를 추측하지 않는다.
    def test_ambiguous(self):
        for text in (None, "", "출산일로부터 60일 이내", "2026.13.01~2026.12.31", "2026.12.31~2026.01.01",
                     "1차 2026.01.01~2026.01.31, 2차 2026.07.01~2026.07.31"):
            self.assertEqual(parse_apply_period(text), ("UNKNOWN", None, None), text)


class FilterTests(unittest.TestCase):
    # 키워드나 지원조건 코드 중 하나라도 맞으면 수집한다.
    def test_keyword_or_code(self):
        self.assertEqual(classify({"서비스명": "임신·출산 진료비 지원"}, {}), "PREGNANCY")
        self.assertEqual(classify({"서비스명": "육아휴직급여"}, {}), "CHILDCARE")
        self.assertEqual(classify({"서비스명": "건강관리 지원"}, {"JA0303": "Y"}), "BIRTH")
        self.assertIsNone(classify({"서비스명": "농업인 지원"}, {"JA0302": None, "JA0303": "N"}))

    # 임신 관련 코드가 전부 Y 인 정책은 코드만으로 수집하지 않는다.
    def test_all_codes_means_unrestricted(self):
        codes = {"JA0301": "Y", "JA0302": "Y", "JA0303": "Y"}
        self.assertIsNone(classify({"서비스명": "시민안전보험"}, codes))
        self.assertEqual(classify({"서비스명": "임산부 영양제 지원"}, codes), "PREGNANCY")

    # 상세 값을 우선하고, 빈 값은 None 으로 저장한다.
    def test_to_policy(self):
        policy = to_policy(
            {"서비스ID": "A1", "서비스명": "출산 지원", "전화문의": "129", "지원대상": " ", "신청기한": "상시신청",
             "수정일시": "20261201093000"},
            {"문의처": "보건소/000", "온라인신청사이트URL": ""}, "BIRTH")
        self.assertEqual((policy.contact, policy.target, policy.apply_url), ("보건소/000", None, None))
        self.assertEqual(policy.apply_period_type, "ALWAYS")
        self.assertEqual(policy.source_updated_at.isoformat(), "2026-12-01T09:30:00+09:00")


class OpenStartTests(unittest.TestCase):
    # 시작일만 적은 글은 시작일을 남긴다. 다른 말이 섞이면 해석하지 않는다.
    def test_open_start(self):
        for text in ("2027년 1월 1일 ~", "2027. 1. 1. 부터"):
            self.assertEqual(parse_apply_period(text), ("UNKNOWN", date(2027, 1, 1), None), text)
        self.assertEqual(parse_apply_period("2027년 1월 1일 이후 출생아"), ("UNKNOWN", None, None))

    # 줄여 쓴 기간도 마감일을 읽는다. 연도가 없거나 기간이 여러 개면 추측하지 않는다.
    def test_short_range(self):
        cases = {
            "2026.3.1. ~ 12.6 ※ 예산소진으로 사업종료": date(2026, 12, 6),
            "’25. 7. 21. ~ '25. 11. 21": date(2025, 11, 21),
            "2026-6~2026-10": date(2026, 10, 31),
            "2026년 6월 17일 ~ 30일": date(2026, 6, 30),
            "[4차] 2026년 11월 2일 ~ 11월 13일": date(2026, 11, 13),
            "2026. 10.~2027. 4.": date(2027, 4, 30),
        }
        for text, end in cases.items():
            self.assertEqual(parse_apply_period(text)[2], end, text)
        for text in ("1월~2월", "2026.1.1~6.30, 7.1~12.31", "2026-01-02", "2026년 1월부터 예산 소진 시까지"):
            self.assertIsNone(parse_apply_period(text)[2], text)
