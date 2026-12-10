from fastapi import APIRouter, Query, Depends, UploadFile, File, Form, Request, Response, HTTPException
from app.service.user_service import get_user_service, UserService
from app.service.s3_service import get_s3_service, S3Service
from app.enum.user_enum import UserProvider
from app.enum.s3_enum import S3Folder
from app.schema.user_schema import UserCreateDTO, UserClaimDTO, UserUpdateDTO, UserResponseDTO, MeResponseDTO
from app.model.user_model import User
from app.service.auth_service import AuthService, get_auth_service
from app.schema.common_schema import ApiResponseDTO
from app.schema.s3_schema import ImageUploadResponseDTO
from app.dependency.auth_dependency import get_access_token, get_current_user
from app.api.my_page_api import router as my_page_router
from app.api.doctor_patient_api import active_mother, check_mother_origin, response as user_response
from datetime import datetime, timezone
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from app.infrastructure.postgresql import get_postgresql_db
from app.model.user_notification_model import UserNotification
from app.model.user_push_device_model import UserPushDevice
from app.model.pregnancy_model import Pregnancy
from app.model.reservation_model import Reservation
from app.service.appointment_notification_service import visit_calendar_link
from app.service.appointment_reminder_service import eligible_visits


router = APIRouter()
router.include_router(my_page_router)


@router.get("/me", response_model=ApiResponseDTO[MeResponseDTO])
async def get_me(
    request: Request,
    response: Response,
    claims: UserClaimDTO = Depends(get_current_user),
    user_service: UserService = Depends(get_user_service),
    auth_service: AuthService = Depends(get_auth_service),
    db: AsyncSession = Depends(get_postgresql_db),
    s3: S3Service = Depends(get_s3_service),
):
    # ID를 프론트에서 받지 않고 검증한 access_token의 ID로만 조회합니다.
    if await auth_service.is_blacklisted_token(get_access_token(request)):
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    try:
        user = await user_service.get_user_by_id(claims.id)
    except HTTPException as error:
        if error.status_code == 404:
            raise HTTPException(status_code=401, detail="로그인이 필요합니다.") from error
        raise
    if not user.user_status:
        raise HTTPException(status_code=403, detail="이용할 수 없는 회원입니다.")
    response.headers["Cache-Control"] = "no-store"
    image_key = await db.scalar(select(User.user_profile_image_key).where(User.id == claims.id))
    me = MeResponseDTO(**user.model_dump(), user_profile_image_url=await s3.get_view_url(image_key) if image_key else None)
    return ApiResponseDTO(success=True, message="내 정보 조회 성공", data=me)

@router.post(
    "/check-user", 
    response_model=ApiResponseDTO
)
async def check_user(
    user_email: str, 
    user_provider: str, 
    user_service = Depends(get_user_service)
):
    await user_service.check_duplicate_user(user_email, user_provider)
    return ApiResponseDTO(
        success=True,
        message="중복되지 않은 사용자",
    )

@router.get(
    "/check-nickname",
    summary="닉네임 중복확인",
    response_model=ApiResponseDTO
)
async def check_nickname(
    user_nickname: str = Query(...),
    user_service: UserService = Depends(get_user_service)
):
    result = await user_service.check_duplicate_nickname(user_nickname)
    message = "사용 가능한 닉네임입니다." if result else "중복된 닉네임입니다."
    return ApiResponseDTO(
        success=True,
        message=message,
        data=result
    )



def notification_data(item):
    return {"id": item.id, "type": item.notification_type, "title": item.title,
            "body": item.body, "link": item.link, "created_at": item.created_at.isoformat(),
            "read": item.read_at is not None}


@router.get("/me/notifications", summary="내 알림 목록", response_model=ApiResponseDTO)
async def my_notifications(unread_only: bool = False, page: int = Query(1, ge=1),
                           size: int = Query(30, ge=1, le=50),
                           user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db)):
    N = UserNotification
    statement = select(N).where(N.user_id == user.id)
    if unread_only:
        statement = statement.where(N.read_at.is_(None))
    rows = (await db.scalars(statement.order_by(N.created_at.desc(), N.id.desc())
                            .offset((page - 1) * size).limit(size + 1))).all()
    unread = await db.scalar(select(func.count()).select_from(N).where(N.user_id == user.id, N.read_at.is_(None)))
    return user_response({"unread_count": unread, "items": [notification_data(n) for n in rows[:size]],
                          "has_more": len(rows) > size})


@router.get("/me/appointment-reminders/{reservation_id}")
async def appointment_reminder(reservation_id: int, user: UserClaimDTO = Depends(active_mother),
                               db: AsyncSession = Depends(get_postgresql_db)):
    row = (await db.execute(eligible_visits().where(
        Reservation.id == reservation_id, Pregnancy.user_id == user.id,
    ))).one_or_none()
    if row is None:
        raise HTTPException(404, "확인할 수 있는 검진 일정이 없어요.")
    visit, _ = row
    return user_response({"link": visit_calendar_link(visit.pregnancy_id, visit.reservations_date)})


@router.get("/me/notifications/{notification_id}")
async def my_notification(notification_id: int, user: UserClaimDTO = Depends(active_mother),
                          db: AsyncSession = Depends(get_postgresql_db)):
    N = UserNotification
    item = await db.scalar(select(N).where(N.user_id == user.id, N.id == notification_id))
    if item is None:
        raise HTTPException(404, "알림을 찾을 수 없습니다.")
    return user_response(notification_data(item))


# 알림 읽음 처리 (id 생략 시 전체)
# POST /users/me/notifications/read
@router.post("/me/notifications/read", summary="알림 읽음 처리", response_model=ApiResponseDTO)
async def read_notifications(request: Request, ids: list[int] | None = Query(None),
                             user: UserClaimDTO = Depends(active_mother),
                             db: AsyncSession = Depends(get_postgresql_db)):
    check_mother_origin(request)
    N = UserNotification
    conditions = [N.user_id == user.id, N.read_at.is_(None)]
    if ids:
        conditions.append(N.id.in_(ids[:100]))
    result = await db.execute(update(N).where(*conditions).values(read_at=datetime.now(timezone.utc)))
    await db.commit()
    return ApiResponseDTO(success=True, message="알림 읽음 처리 완료", data={"updated": result.rowcount})


class ExpoPushDeviceDTO(BaseModel):
    token: str = Field(max_length=240, pattern=r"^(ExpoPushToken|ExponentPushToken)\[[a-zA-Z0-9_-]+\]$")


@router.put("/me/push-device")
async def register_push_device(values: ExpoPushDeviceDTO, request: Request,
                               user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db)):
    check_mother_origin(request)
    D = UserPushDevice
    await db.execute(insert(D).values(expo_token=values.token, user_id=user.id)
                     .on_conflict_do_update(index_elements=[D.expo_token], set_={"user_id": user.id}))
    await db.commit()
    return user_response(None)


@router.delete("/me/push-device")
async def unregister_push_device(values: ExpoPushDeviceDTO, request: Request,
                                 user: UserClaimDTO = Depends(active_mother), db: AsyncSession = Depends(get_postgresql_db)):
    check_mother_origin(request)
    D = UserPushDevice
    await db.execute(delete(D).where(D.expo_token == values.token, D.user_id == user.id))
    await db.commit()
    return user_response(None)


# 내가 쓴 글 (게시중 + 블라인드). 블라인드 글은 최근 처리 사유를 함께 돌려준다.
# GET /users/me/posts
@router.get("/me/posts", summary="내가 쓴 글 목록", response_model=ApiResponseDTO)
async def my_posts(page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=50),
                   user: UserClaimDTO = Depends(get_current_user), db: AsyncSession = Depends(get_postgresql_db)):
    from app.model.post_model import Post
    from app.model.post_report_model import PostReport as R
    from app.repository.community_repository import _comment_count, _view_count
    where = [Post.user_id == user.id, Post.post_status.in_(("POSTING", "BLOCKED"))]
    total = await db.scalar(select(func.count()).select_from(Post).where(*where))
    blocked = await db.scalar(select(func.count()).select_from(Post).where(Post.user_id == user.id, Post.post_status == "BLOCKED"))
    rows = (await db.execute(select(Post, _comment_count(), _view_count()).where(*where)
        .order_by(Post.post_created_at.desc(), Post.id.desc()).offset((page - 1) * size).limit(size))).all()
    reasons = {}
    blocked_ids = [p.id for p, _, _ in rows if p.post_status == "BLOCKED"]
    if blocked_ids:
        for r in (await db.execute(select(R.post_id, R.handled_reason, R.handled_at).where(
                R.post_id.in_(blocked_ids), R.handled_action == "BLOCK", R.reverted_at.is_(None))
                .order_by(R.handled_at))).all():
            reasons[r.post_id] = r  # 같은 글은 가장 최근 처리로 덮는다
    items = []
    for post, comments, views in rows:
        r = reasons.get(post.id)
        items.append({"id": post.id, "title": post.post_title, "category": post.post_category, "status": post.post_status,
            "created_at": post.post_created_at.isoformat(), "likes": post.post_like, "comments": comments, "views": views,
            "blocked_reason": r.handled_reason if r else None,
            "blocked_at": r.handled_at.isoformat() if r and r.handled_at else None})
    return ApiResponseDTO(success=True, message="내가 쓴 글 조회 성공",
        data={"items": items, "total": total, "blocked_count": blocked, "page": page, "size": size})
