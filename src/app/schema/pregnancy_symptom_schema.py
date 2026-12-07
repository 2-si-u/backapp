from pydantic import BaseModel
from app.enum.pregnancy_enum import PregSymptomType

# VO (ERD 테이블: pregnancy_symptoms / 산모 증상 종류)
class PregnancySymptomVO(BaseModel):
    id: int

    preg_symptoms_type: PregSymptomType

    pregnancy_record_id: int


# ---------------------------------------------------------------------------
# 증상 기록 페이지 (/pregnancies/{pregnancy_id}/symptoms/today) DTO
# ---------------------------------------------------------------------------
import json
from datetime import date
from pydantic import Field, field_validator, model_validator
from app.enum.pregnancy_enum import PregRecordCondition

MEMO_MAX_LENGTH = 300  # 추가 메모 최대 글자 수 (화면의 "0 / 300")


# 1. 오늘의 증상 기록 저장 요청 (STEP 1~4 입력값)
#    pregnancy_id는 받지 않고 로그인한 회원의 임신 정보로 서버에서 확인한다.
class SymptomTodaySaveDTO(BaseModel):
    condition: PregRecordCondition                                  # STEP 1: 오늘 컨디션
    symptoms: list[PregSymptomType] = Field(default_factory=list)   # STEP 2: 증상 (복수 선택, 없으면 "증상 없음")
    intensities: dict[PregSymptomType, int] = Field(default_factory=dict)  # STEP 3: 증상별 강도 (1~5)
    memo: str | None = Field(default=None, max_length=MEMO_MAX_LENGTH)     # STEP 4: 추가 메모
    # 수정할 기록 날짜 (한국 시간). 없으면 오늘 기록을 저장한다. 지난 날짜면 그날 이미 있는 기록만 수정한다.
    record_date: date | None = None

    # 중복 선택된 증상은 하나로 합치되 선택 순서는 유지한다.
    @field_validator("symptoms")
    @classmethod
    def dedupe_symptoms(cls, value: list[PregSymptomType]) -> list[PregSymptomType]:
        return list(dict.fromkeys(value))

    # 공백만 있는 메모는 저장하지 않는다.
    @field_validator("memo")
    @classmethod
    def clean_memo(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    # 선택한 증상마다 강도(1~5)가 있어야 하고, 선택하지 않은 증상의 강도는 받지 않는다.
    @model_validator(mode="after")
    def check_intensities(self):
        if set(self.intensities) != set(self.symptoms):
            raise ValueError("선택한 증상과 강도 입력 대상이 일치해야 합니다.")
        if any(not 1 <= level <= 5 for level in self.intensities.values()):
            raise ValueError("증상 강도는 1~5 사이여야 합니다.")
        return self


# 2. 증상 한 건 응답 (증상 종류 + 강도)
class SymptomItemDTO(BaseModel):
    type: PregSymptomType
    intensity: int | None = None  # 강도 정보가 없는 과거 기록은 None


# 3. 증상 기록 한 건 응답 (오늘의 기록 / 최근 기록 공통)
class SymptomRecordResponseDTO(BaseModel):
    id: int
    record_date: date                       # 기록 날짜 (한국 시간 기준)
    condition: PregRecordCondition
    symptoms: list[SymptomItemDTO]
    memo: str | None = None


# 4. 증상 기록 페이지 조회 응답 (오늘 기록 + 최근 기록)
class SymptomTodayResponseDTO(BaseModel):
    today: date                                     # 서버 기준 오늘 날짜 (한국 시간)
    record: SymptomRecordResponseDTO | None = None  # 오늘 이미 저장한 기록 (없으면 None)
    recent_records: list[SymptomRecordResponseDTO]  # 오늘을 제외한 최근 증상 기록
    writable: bool                                  # 종료된 임신이면 False (조회만 가능)


# 설문 응답(preg_record_survey_answers) JSON 직렬화/역직렬화 (강도를 이 컬럼에 저장한다)
def dump_survey_answers(intensities: dict[PregSymptomType, int]) -> str:
    return json.dumps({"intensities": {k.value: v for k, v in intensities.items()}}, ensure_ascii=False)


def load_intensities(raw: str | None) -> dict[str, int]:
    try:
        data = json.loads(raw or "{}")
        return {str(k): int(v) for k, v in data.get("intensities", {}).items()}
    except (ValueError, TypeError, AttributeError):
        return {}


# ---------------------------------------------------------------------------
# 증상 목록 / 월 요약 / 상세 페이지 DTO
# ---------------------------------------------------------------------------
from datetime import datetime  # noqa: E402


# 1. 증상 목록의 한 줄 (날짜별 기록 카드)
class SymptomListItemDTO(BaseModel):
    id: int
    record_date: date                       # 기록 날짜 (한국 시간)
    condition: PregRecordCondition
    symptoms: list[SymptomItemDTO]
    memo: str | None = None
    average_intensity: float | None = None  # 선택한 증상 강도의 평균 (증상이 없으면 None)


# 2. 증상 목록 응답 (페이지 단위: "이전 기록 더보기"로 이어서 불러온다)
class SymptomListResponseDTO(BaseModel):
    items: list[SymptomListItemDTO]
    total_count: int
    offset: int
    limit: int
    has_more: bool


# 3. 증상 횟수 (자주 나타난 증상 / 주간 반복 증상)
class SymptomTopDTO(BaseModel):
    type: PregSymptomType
    count: int


# 4. 월 증상 요약 응답 (기록한 날, 평균 컨디션, 평균 강도, 자주 나타난 증상, 컨디션 분포)
class SymptomSummaryResponseDTO(BaseModel):
    year: int
    month: int
    recorded_days: int
    average_condition: PregRecordCondition | None = None
    average_intensity: float | None = None
    top_symptoms: list[SymptomTopDTO]
    condition_distribution: dict[PregRecordCondition, int]


# 5. 이번 주(기록 날짜 기준 최근 7일) 컨디션 한 칸
class SymptomWeekDayDTO(BaseModel):
    date: date
    record_id: int | None = None
    condition: PregRecordCondition | None = None


# 6. 이전/다음 기록 요약
class SymptomNeighborDTO(BaseModel):
    id: int
    record_date: date
    condition: PregRecordCondition
    symptoms: list[PregSymptomType]


# 7. 증상 기록 상세 응답
class SymptomDetailResponseDTO(BaseModel):
    id: int
    record_date: date
    recorded_at: datetime                   # 기록한 시각
    condition: PregRecordCondition
    symptoms: list[SymptomItemDTO]
    memo: str | None = None
    writable: bool                          # 종료된 임신이면 False
    week: list[SymptomWeekDayDTO]           # 기록 날짜를 마지막 날로 하는 7일
    previous: SymptomNeighborDTO | None = None
    next: SymptomNeighborDTO | None = None
    week_top_symptom: SymptomTopDTO | None = None  # 이 기록의 증상 중 이번 주에 가장 많이 기록된 증상
