from datetime import datetime, timedelta
from math import floor, isfinite

from app.util.gestation_util import KST


def predicted_delivery_date(
    visited_at: datetime, gestational_day: int | None, predicted_weeks: float | None
) -> str | None:
    if type(gestational_day) is not int or type(predicted_weeks) not in (int, float):
        return None
    # 예측 당시 마지막 생리 시작일을 복원해 이후 기본정보 수정에도 검진별 결과를 유지합니다.
    try:
        if not isfinite(predicted_weeks) or predicted_weeks <= 0:
            return None
        visit_date = visited_at.astimezone(KST).date()
        predicted_days = floor(predicted_weeks * 7 + 0.5)
        return (visit_date + timedelta(days=predicted_days - gestational_day)).isoformat()
    except OverflowError:
        return None
