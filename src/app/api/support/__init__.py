from fastapi import APIRouter

from app.api.support import support_admin_api, support_policy_api

# 지원 정책 API 를 하나로 묶는다. main.py 에서 이 router 를 한 번만 등록하면 된다.
router = APIRouter()
router.include_router(support_policy_api.router, prefix="/support-policies", tags=["support-policies"])
# 관리자 로그인 쿠키는 /admin 경로에만 전송되므로 주소가 /admin 으로 시작해야 한다.
router.include_router(support_admin_api.router, prefix="/admin/support-policies", tags=["support-admin"])
