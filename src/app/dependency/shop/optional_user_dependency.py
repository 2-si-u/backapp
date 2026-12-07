from fastapi import HTTPException, Request

from app.dependency.auth_dependency import get_current_user
from app.schema.user_schema import UserClaimDTO


# 로그인하지 않아도 볼 수 있는 화면에서 쓴다. 로그인했으면 사용자 정보를, 아니면 None 을 돌려준다.
def get_optional_user(request: Request) -> UserClaimDTO | None:
    try:
        return get_current_user(request)
    except HTTPException:
        return None
