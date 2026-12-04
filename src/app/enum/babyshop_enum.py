from enum import Enum

class OrderStatusEnum(str, Enum):
    PLACED = "PLACED"        # 주문 접수 
    UNSHIPPED = "UNSHIPPED"    # 상품 준비 중
    ONDELIVERY = "ONDELIVERY"  # 배송중
    COMPLETE = "COMPLETE"      # 배송 완료

# 상품 목록 정렬
class ProductSortEnum(str, Enum):
    LATEST = "LATEST"           # 최신순
    PRICE_LOW = "PRICE_LOW"     # 낮은 가격순
    PRICE_HIGH = "PRICE_HIGH"   # 높은 가격순
    POPULAR = "POPULAR"         # 인기순
    
# 상품 문의 답변 상태 (inquiry 파일들이 사용)
class InquiryStatusEnum(str, Enum):
    WAITING = "WAITING"     # 답변 대기
    ANSWERED = "ANSWERED"   # 답변 완료
    
# 결제
class PaymentStatusEnum(str, Enum):
    PENDING = "PENDING"     # 결제 대기
    PAID = "PAID"           # 결제 완료
    FAILED = "FAILED"       # 결제 실패
    REFUNDED = "REFUNDED"   # 환불 완료

# 결제 수단 
class PaymentMethodEnum(str, Enum):
    CARD = "CARD"                       # 카드
    BANK_TRANSFER = "BANK_TRANSFER"     # 계좌이체
    EASY_PAY = "EASY_PAY"               # 간편계좌
    VIRTUAL_ACCOUNT = "VIRTUAL_ACCOUNT" # 무통장 입금
