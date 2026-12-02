from pydantic import BaseModel
from app.enum.user_enum import UserProvider
from datetime import datetime

# DTO
class LoginRequestDTO(BaseModel):
    user_email: str
    user_provider: UserProvider | None = None

    class Config:
        from_attributes = True

        
class SocialLoginRequestDTO(BaseModel):
    user_email: str
    user_provider_id: str | None = None
    user_provider:  UserProvider | None = None

    class Config:
        from_attributes = True


class JwtTokenDTO(BaseModel):
    access_token: str | None = None
    refresh_token: str | None = None

    class Config:
        from_attributes = True


# 소셜 로그인 후 추가정보 입력 요청 (pending_token: 콜백에서 발급한 임시 키)
class SocialJoinRequestDTO(BaseModel):
    pending_token: str
    user_nickname: str
    user_phone: str
    user_name: str
    user_birth: datetime
    # 필수 약관 동의 (둘 다 True여야 가입 가능, 서버에서 다시 검증)
    agree_terms: bool
    agree_health_data: bool

    class Config:
        from_attributes = True


# 모바일 앱: 소셜 로그인 후 받은 1회용 login_code를 토큰으로 교환
class AppTokenRequestDTO(BaseModel):
    login_code: str


# 모바일 앱: 쿠키 대신 본문으로 refresh_token을 보내 access_token 재발급
class AppRefreshRequestDTO(BaseModel):
    refresh_token: str
