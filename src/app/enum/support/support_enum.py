from enum import StrEnum


# 정책 카테고리 (우리 서비스 기준 분류)
class SupportCategoryEnum(StrEnum):
    PREPARATION = "PREPARATION"  # 임신 준비·난임
    PREGNANCY = "PREGNANCY"      # 임신
    BIRTH = "BIRTH"              # 출산
    CHILDCARE = "CHILDCARE"      # 육아·양육


# 정책 상태
class SupportStatusEnum(StrEnum):
    ACTIVE = "ACTIVE"      # 원본에서 확인되는 정책
    INACTIVE = "INACTIVE"  # 원본 목록에서 사라진 정책


# 신청 기간 유형
class ApplyPeriodTypeEnum(StrEnum):
    PERIOD = "PERIOD"              # 시작일·마감일이 있음
    ALWAYS = "ALWAYS"              # 상시
    UNTIL_BUDGET = "UNTIL_BUDGET"  # 예산 소진 시까지
    UNKNOWN = "UNKNOWN"            # 해석할 수 없음 (원문을 보여준다)


# 수집 1회의 결과
class SupportSyncStatusEnum(StrEnum):
    SUCCESS = "SUCCESS"  # 전부 성공
    PARTIAL = "PARTIAL"  # 일부 실패
    FAILED = "FAILED"    # 저장한 것이 없음


# 목록 정렬 방식
class SupportSortEnum(StrEnum):
    LATEST = "LATEST"      # 최신순 (원본 수정일)
    DEADLINE = "DEADLINE"  # 마감 임박순


class SupportSearchScopeEnum(StrEnum):
    ALL = "ALL"          # 제목·요약·대상·기관
    TITLE = "TITLE"      # 제목
    CONTENT = "CONTENT"  # 요약·대상
    AGENCY = "AGENCY"    # 담당 기관
