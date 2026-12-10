"""정부24 응답을 걸러 내고 우리 형식으로 바꾸는 함수."""
from datetime import datetime, timedelta, timezone

from app.enum.support.support_enum import SupportCategoryEnum
from app.schema.support.support_policy_schema import SupportPolicyDTO
from app.util.support.apply_period_util import parse_apply_period

SOURCE_GOV24 = "GOV24"
KST = timezone(timedelta(hours=9))
# 신청 기간을 알 수 없는 정책은 원본 수정일이 이 기간 안인 것만 저장하고 보여준다.
UNKNOWN_PERIOD_MAX_AGE = timedelta(days=365)

# 카테고리별 (지원조건 코드, 키워드). 위에 있는 분류가 먼저 선택된다.
CATEGORY_RULES = (
    (SupportCategoryEnum.PREPARATION, "JA0301", ("난임", "예비부모", "임신 준비", "임신준비")),
    (SupportCategoryEnum.CHILDCARE, None, ("육아", "보육", "양육", "영유아", "아동수당", "부모급여")),
    (SupportCategoryEnum.PREGNANCY, "JA0302", ("임신", "임산부")),
    (SupportCategoryEnum.BIRTH, "JA0303", ("출산", "분만", "산모", "신생아", "첫만남", "입양")),
)


# 빈 문자열은 None 으로 바꾸고 앞뒤 공백을 지운다.
def clean(value) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


# 지원조건 코드가 해당되는지 확인한다. 실제 응답 값은 해당하면 "Y", 아니면 null 이다.
def has_code(condition: dict, code: str) -> bool:
    return condition.get(code) == "Y"


# 임신 관련 코드가 모두 "Y"이면 대상 제한이 없는 정책(시민안전보험 등)이므로 판단 근거로 쓰지 않는다.
def is_unrestricted(condition: dict) -> bool:
    return all(has_code(condition, code) for _, code, _ in CATEGORY_RULES if code)


# 원본의 일시 문자열을 datetime 으로 바꾼다. 알 수 없는 형식이면 None.
def parse_datetime(value) -> datetime | None:
    text = clean(value)
    if not text:
        return None
    try:
        parsed = datetime.strptime(text, "%Y%m%d%H%M%S") if len(text) == 14 and text.isdigit() else datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=KST)


# 임신·출산·육아 관련이면 카테고리를, 관련 없으면 None 을 돌려준다.
def classify(service: dict, condition: dict) -> SupportCategoryEnum | None:
    title = clean(service.get("서비스명")) or ""
    body = " ".join(clean(service.get(key)) or "" for key in ("서비스목적요약", "지원대상"))
    # 1) 제목 키워드  2) API 지원조건 코드  3) 요약·대상 키워드 순서로 판단한다.
    for category, _, words in CATEGORY_RULES:
        if any(word in title for word in words):
            return category
    if not is_unrestricted(condition):
        for category, code, _ in CATEGORY_RULES:
            if code and has_code(condition, code):
                return category
    for category, _, words in CATEGORY_RULES:
        if any(word in body for word in words):
            return category
    return None


# 목록 1건과 상세 1건을 합쳐 저장용 DTO 로 바꾼다. 필수값이 없으면 오류가 난다.
def to_policy(service: dict, detail: dict, category: SupportCategoryEnum) -> SupportPolicyDTO:
    # 상세에 값이 있으면 상세를, 없으면 목록 값을 쓴다.
    def pick(*keys):
        for row in (detail, service):
            for key in keys:
                if text := clean(row.get(key)):
                    return text
        return None

    period_text = pick("신청기한")
    period_type, start, end = parse_apply_period(" ".join(filter(None, (pick("신청기한유형"), period_text))))
    return SupportPolicyDTO(
        source=SOURCE_GOV24,
        external_id=clean(service.get("서비스ID")) or "",
        title=pick("서비스명") or "",
        category=category,
        service_field=pick("서비스분야"),
        summary=pick("서비스목적요약", "서비스목적"),
        content=pick("지원내용"),
        target=pick("지원대상"),
        eligibility=pick("선정기준"),
        apply_method=pick("신청방법"),
        apply_start_date=start,
        apply_end_date=end,
        apply_period_text=period_text or pick("신청기한유형"),
        apply_period_type=period_type,
        agency=pick("소관기관명"),
        contact=pick("문의처", "전화문의"),
        apply_url=pick("온라인신청사이트URL"),
        source_url=pick("상세조회URL"),
        source_created_at=parse_datetime(service.get("등록일시")),
        source_updated_at=parse_datetime(pick("수정일시")),
    )
