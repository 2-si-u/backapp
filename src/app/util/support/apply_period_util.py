import re
from datetime import date

from app.enum.support.support_enum import ApplyPeriodTypeEnum

# 2026-01-02, 2026.1.2., 2026/01/02, 2026년 1월 2일 형태의 날짜 (뒤의 요일 괄호는 무시)
_DATE = r"(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*[.일]?(?:\s*\([^)]*\))?"
_RANGE = re.compile(_DATE + r"\s*(?:~|∼|〜|-|부터)\s*" + _DATE)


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


# 신청 기간 원문을 (유형, 시작일, 마감일)로 해석한다.
def parse_apply_period(text: str | None) -> tuple[ApplyPeriodTypeEnum, date | None, date | None]:
    if not text:
        return ApplyPeriodTypeEnum.UNKNOWN, None, None
    compact = text.replace(" ", "")
    start, end = parse_date_range(text)
    if "예산" in compact and "소진" in compact:
        return ApplyPeriodTypeEnum.UNTIL_BUDGET, start, end
    if start:
        return ApplyPeriodTypeEnum.PERIOD, start, end
    if any(word in compact for word in ("상시", "연중", "수시")):
        return ApplyPeriodTypeEnum.ALWAYS, None, None
    return ApplyPeriodTypeEnum.UNKNOWN, None, None
