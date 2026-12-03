from fastapi import APIRouter, Depends, Request, Response

from app.api.community_api import get_optional_user_id
from app.schema.common_schema import ApiResponseDTO
from app.schema.main_schema import MainPageDTO
from app.service.auth_service import AuthService, get_auth_service
from app.service.main_service import MainService, get_main_service

router = APIRouter()


# 메인 페이지 조회 (GET /main)
# 비로그인도 호출할 수 있고, 로그인했으면 본인의 임신 여정과 이번 달 일정이 함께 담긴다.
@router.get("", summary="메인 페이지 조회", response_model=ApiResponseDTO[MainPageDTO])
async def get_main_page(
    request: Request,
    response: Response,
    user_id: int | None = Depends(get_optional_user_id),
    main_service: MainService = Depends(get_main_service),
    auth_service: AuthService = Depends(get_auth_service),
):
    # 로그아웃 처리된 토큰은 비로그인으로 본다.
    if user_id is not None and await auth_service.is_blacklisted_token(request.cookies.get("access_token")):
        user_id = None

    data = await main_service.get_main_page(user_id)
    response.headers["Cache-Control"] = "no-store"  # 개인 정보가 담기므로 캐시 금지
    return ApiResponseDTO(success=True, message="메인 페이지 조회 성공", data=data)

# from fastapi import APIRouter, Depends, Request, HTTPException
# from app.api import main_api   # 기존 import 줄에 main_api 추가

# app.include_router(main_api.router, prefix="/main", tags=["main"])
# from app.dependency.auth_dependency import get_current_user
# from app.schema.common_schema import ApiResponseDTO
# from app.schema.main_schema import MainDTO
# from app.service.main_service import MainService, get_main_service

# router = APIRouter()


# # 로그인한 경우에만 사용자 id 를 돌려준다 (메인 페이지는 비로그인도 볼 수 있어야 하므로)
# def get_optional_user_id(request: Request) -> int | None:
#     try:
#         return get_current_user(request).id
#     except HTTPException:
#         return None


# # 메인 페이지 조회
# # GET /main
# #   - 로그인 O + 진행 중인 임신 O : 주차, 이달의 일정, 증상일지, 병원기록, 인기글
# #   - 로그인 X 또는 임신 정보 X   : 인기글만 (나머지는 null)
# @router.get("", summary="메인 페이지 조회", response_model=ApiResponseDTO[MainDTO])
# async def get_main(
#     user_id: int | None = Depends(get_optional_user_id),
#     service: MainService = Depends(get_main_service),
# ):
#     data = await service.get_main(user_id)
#     return ApiResponseDTO(success=True, message="메인 페이지 조회 성공", data=data)

