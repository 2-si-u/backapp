import calendar
import re
from datetime import date

from app.enum.support.support_enum import ApplyPeriodTypeEnum

# 2026-01-02, 2026.1.2., 2026/01/02, 2026년 1월 2일 형태의 날짜 (뒤의 요일 괄호는 무시)
_DATE = r"(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*[.일]?(?:\s*\([^)]*\))?"
_RANGE = re.compile(_DATE + r"\s*(?:~|∼|〜|-|부터)\s*" + _DATE)
# 마감 없이 "2027년 1월 1일 ~", "2027.1.1.부터" 처럼 시작일만 적은 글
_OPEN_START = re.compile(_DATE + r"\s*(?:~|∼|〜|부터)")


# "시작일 ~ 마감일"이 딱 한 번 나올 때만 날짜를 돌려준다. 애매하면 (None, None)
def parse_date_range(text: str) -> tuple[date | None, date | None]:
    matches = _RANGE.findall(text)
    if len(matches) != 1:
        return None, None
    numbers = [int(value) for value in matches[0]]
    try:
        start, end = date(*numbers[:3]), date(*numbers[3:])
    except ValueError:  # 13월처럼 없는 날짜
        return None, None
    return (start, end) if start <= end else (None, None)


# 줄여 쓴 기간: "2026.3.1.~12.6", "’25.7.21~'25.11.21", "2026-6~2026-10", "2026년 6월 17일 ~ 30일"
_YEAR = r"(?:\d{4}|['’‘]\d{2})"
_TAIL = r"(?:\s*\([^)]*\))?(?:\s*\d{1,2}시)?"
_SHORT_RANGE = re.compile(
    rf"(?P<y1>{_YEAR})\s*[.\-/년]\s*(?P<m1>\d{{1,2}})(?!\d)(?:\s*[.\-/월]\s*(?P<d1>\d{{1,2}})(?!\d)\s*[.일]?|\s*[.월]?){_TAIL}"
    rf"\s*(?:~|∼|〜|부터)\s*"
    rf"(?:(?P<y2>{_YEAR})\s*[.\-/년]\s*)?"
    rf"(?:(?P<day_only>\d{{1,2}})\s*일|(?P<m2>\d{{1,2}})(?!\d)(?:\s*[.\-/월]\s*(?P<d2>\d{{1,2}})(?!\d)\s*[.일]?|\s*[.월]?))"
)


# 줄여 쓴 기간을 해석한다. 연도를 생략한 마감일은 시작 연도, 일을 생략하면 달의 처음·마지막 날이다.
def parse_short_range(text: str) -> tuple[date | None, date | None]:
    if len(re.findall(r"[~∼〜]", text)) > 1:  # 기간이 여러 개면 추측하지 않는다.
        return None, None
    matches = list(_SHORT_RANGE.finditer(text))
    if len(matches) != 1:
        return None, None
    found = matches[0]
    year = lambda value: int(value) if len(value) == 4 else 2000 + int(value[1:])
    try:
        start_year, start_month = year(found["y1"]), int(found["m1"])
        start = date(start_year, start_month, int(found["d1"] or 1))
        end_year = year(found["y2"]) if found["y2"] else start_year
        if found["day_only"]:
            if not found["d1"]:
                return None, None
            end = date(end_year, start_month, int(found["day_only"]))
        else:
            end_month = int(found["m2"])
            end = date(end_year, end_month, int(found["d2"] or calendar.monthrange(end_year, end_month)[1]))
    except (ValueError, calendar.IllegalMonthError):
        return None, None
    return (start, end) if start <= end else (None, None)


# 글 전체가 시작일만 적은 형태면 그 날짜를 돌려준다.
def parse_open_start(text: str) -> date | None:
    match = _OPEN_START.fullmatch(text.strip())
    if not match:
        return None
    try:
        return date(*[int(value) for value in match.groups()])
    except ValueError:
        return None


# 신청 기간 원문을 (유형, 시작일, 마감일)로 해석한다.
def parse_apply_period(text: str | None) -> tuple[ApplyPeriodTypeEnum, date | None, date | None]:
    if not text:
        return ApplyPeriodTypeEnum.UNKNOWN, None, None
    compact = text.replace(" ", "")
    start, end = parse_date_range(text)
    if not start:
        start, end = parse_short_range(text)
    if "예산" in compact and "소진" in compact:
        return ApplyPeriodTypeEnum.UNTIL_BUDGET, start, end
    if start:
        return ApplyPeriodTypeEnum.PERIOD, start, end
    if any(word in compact for word in ("상시", "연중", "수시")):
        return ApplyPeriodTypeEnum.ALWAYS, None, None
    # 마감을 알 수 없으므로 UNKNOWN 으로 두되, 시작일은 남겨 시작 전에는 숨긴다.
    return ApplyPeriodTypeEnum.UNKNOWN, parse_open_start(text), None
