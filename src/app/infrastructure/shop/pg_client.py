import base64
import os

import httpx
from dotenv import load_dotenv
from fastapi import HTTPException

load_dotenv()

# 토스페이먼츠 결제 API. 비밀 키(PG_SECRET_KEY)는 서버에만 둔다.
PG_API_URL = "https://api.tosspayments.com/v1/payments"


async def _post(url: str, body: dict) -> dict:
    secret_key = os.getenv("PG_SECRET_KEY")
    if not secret_key:
        raise HTTPException(status_code=500, detail="결제 설정이 되어 있지 않습니다.")

    token = base64.b64encode(f"{secret_key}:".encode()).decode()
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.post(url, json=body, headers={"Authorization": f"Basic {token}"})
    if response.status_code != 200:
        raise HTTPException(status_code=400, detail=response.json().get("message", "결제 요청에 실패했습니다."))
    return response.json()


# 결제 승인: 결제창에서 돌아온 결제를 최종 확정한다.
async def confirm_payment(payment_key: str, order_number: str, amount: int) -> dict:
    return await _post(f"{PG_API_URL}/confirm", {"paymentKey": payment_key, "orderId": order_number, "amount": amount})


# 결제 취소: 전액 환불한다.
async def cancel_payment(payment_key: str, reason: str) -> dict:
    return await _post(f"{PG_API_URL}/{payment_key}/cancel", {"cancelReason": reason})
