from enum import Enum


# 상품 카테고리 (웹 shop.data.ts 의 key 와 같은 값)
class CategoryEnum(str, Enum):
    MOM = "mom"          # 엄마 케어
    CLOTHES = "clothes"  # 의류·잡화
    FEEDING = "feeding"  # 수유·이유
    SLEEP = "sleep"      # 수면·침구
    BATH = "bath"        # 목욕·위생
    PLAY = "play"        # 외출·놀이
    GIFT = "gift"        # 선물 세트


# 상품 이미지 종류
class ImageKindEnum(str, Enum):
    MAIN = "MAIN"      # 갤러리
    DETAIL = "DETAIL"  # 상세 설명


# 상품 문의 유형
class InquiryTypeEnum(str, Enum):
    PRODUCT = "PRODUCT"  # 상품 정보
    OPTION = "OPTION"    # 옵션·사이즈
    RESTOCK = "RESTOCK"  # 재입고
    ETC = "ETC"          # 기타


# 교환·반품 구분
class ReturnTypeEnum(str, Enum):
    EXCHANGE = "EXCHANGE"  # 교환
    RETURN = "RETURN"      # 반품


# 교환·반품 처리 상태
class ReturnStatusEnum(str, Enum):
    REQUESTED = "REQUESTED"  # 접수
    APPROVED = "APPROVED"    # 승인
    REJECTED = "REJECTED"    # 거절
    COMPLETED = "COMPLETED"  # 처리 완료


# 쿠폰 할인 방식
class CouponTypeEnum(str, Enum):
    FIXED = "FIXED"      # 정액 (원)
    PERCENT = "PERCENT"  # 정률 (%)
