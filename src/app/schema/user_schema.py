import re
from pydantic import BaseModel, field_validator
from datetime import datetime
from app.enum.user_enum import UserProvider
# VO (ERD 테이블: users / 회원)
class UserVO(BaseModel):
    id: int

    user_name: str
    user_provider: UserProvider
    user_provider_id: str
    user_email: str
    user_nickname: str
    user_phone: str
    user_birth: datetime
    user_status: bool
    user_created_at: datetime
    user_deleted_at: datetime | None = None
    user_code: str
    user_profile_image_key: str | None = None


class ProfileImageResponseDTO(BaseModel):
    user_profile_image_url: str


class ProfileEditDTO(BaseModel):
    user_nickname: str
    # 기존 화면에서 이름을 보내지 않아도 저장된 이름을 유지합니다.
    user_name: str | None = None
    user_phone: str

    @field_validator("user_nickname")
    @classmethod
    def validate_nickname(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("닉네임을 입력해 주세요.")
        if any(char.isspace() for char in value):
            raise ValueError("닉네임에는 띄어쓰기를 넣을 수 없어요.")
        if not 2 <= len(value) <= 10:
            raise ValueError("닉네임은 2~10자로 입력해 주세요.")
        if not re.fullmatch(r"[가-힣A-Za-z0-9]+", value):
            raise ValueError("닉네임에는 한글, 영문, 숫자만 사용할 수 있어요.")
        return value

    @field_validator("user_name")
    @classmethod
    def validate_name(cls, value: str | None) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("이름을 입력해 주세요.")
        if len(value) > 40:
            raise ValueError("이름은 40자 이내로 입력해 주세요.")
        if not value.isprintable():
            raise ValueError("이름에 줄바꿈이나 표시할 수 없는 문자를 넣을 수 없어요.")
        return value

    @field_validator("user_phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("휴대폰 번호를 입력해 주세요.")
        if not re.fullmatch(r"[0-9-]+", value):
            raise ValueError("휴대폰 번호에는 숫자와 하이픈(-)만 입력할 수 있어요.")
        digits = value.replace("-", "")
        if not 10 <= len(digits) <= 11:
            raise ValueError("휴대폰 번호는 숫자 10~11자리로 입력해 주세요.")
        return digits


# DTO
# 1. 소셜 로그인 후 추가정보 입력 시 받는 값 -> 이 값으로 최초 가입(DB 저장)
class UserCreateDTO(BaseModel):
    user_provider: UserProvider
    user_provider_id: str
    user_email: str
    user_name: str
    user_nickname: str
    user_phone: str
    user_birth: datetime

    class Config:
        from_attributes = True


# 2. 회원 정보 수정
class UserUpdateDTO(BaseModel):
    user_nickname: str | None = None
    user_phone: str | None = None

    class Config:
        from_attributes = True


# 3. 회원 정보 응답
class UserResponseDTO(BaseModel):
    id: int
    user_name: str
    user_provider: UserProvider
    user_provider_id: str
    user_email: str
    user_nickname: str
    user_phone: str
    user_status: bool
    user_created_at: datetime

    class Config:
        from_attributes = True


# /users/me 응답: 로그인 확인과 함께 프로필 사진 주소(없으면 None)를 돌려줍니다.
class MeResponseDTO(UserResponseDTO):
    user_profile_image_url: str | None = None


# 토큰에 들어갈 최소한의 유저 정보
class UserClaimDTO(BaseModel):
    id: int
    user_provider: UserProvider

    class Config:
        from_attributes = True
