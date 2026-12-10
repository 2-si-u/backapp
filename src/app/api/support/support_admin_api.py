from fastapi import APIRouter, Depends, HTTPException, Request

from app.schema.common_schema import ApiResponseDTO
from app.schema.support.support_api_schema import SupportSyncStatusDTO
from app.schema.support.support_policy_schema import SupportSyncResultDTO
from app.service.admin_auth_service import check_admin_origin, require_admin
from app.service.support.support_policy_service import SupportPolicyService, get_support_policy_service
from app.service.support.support_sync_service import (
    SupportApiKeyMissingError, SupportSyncRunningError, run_support_sync,
)

router = APIRouter()


# 수동 수집 실행. 수집이 끝난 뒤 결과를 돌려줍니다.
@router.post("/sync", response_model=ApiResponseDTO[SupportSyncResultDTO])
async def start_support_sync(request: Request, username: str = Depends(require_admin)):
    check_admin_origin(request)
    try:
        result = await run_support_sync()
    except SupportSyncRunningError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except SupportApiKeyMissingError as error:
        raise HTTPException(status_code=503, detail=str(error))
    succeeded = result.status != "FAILED"
    return ApiResponseDTO(success=succeeded, message="지원 정책 수집 완료" if succeeded else "지원 정책 수집 실패", data=result)


# 마지막 수집 결과와 현재 상태
@router.get("/sync", response_model=ApiResponseDTO[SupportSyncStatusDTO])
async def get_support_sync_status(
    username: str = Depends(require_admin),
    service: SupportPolicyService = Depends(get_support_policy_service),
):
    return ApiResponseDTO(success=True, message="지원 정책 수집 상태 조회 성공", data=await service.get_sync_status())
