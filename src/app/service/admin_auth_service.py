"""로컬 운영 관리자 인증. 비밀번호 해시는 서버 환경변수에만 둡니다."""
import hashlib
import hmac
import os
import secrets
from fastapi import Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from app.repository.redis_repository import RedisRepository, get_redis_repository

ADMIN_COOKIE = "nestep_admin_session"
ADMIN_TTL = 3600


def admin_frontend_url():
    return os.getenv("ADMIN_FRONTEND_URL", "http://localhost:3002").rstrip("/")


def admin_secure():
    return admin_frontend_url().startswith("https://")


def check_admin_origin(request: Request):
    if request.headers.get("origin") != admin_frontend_url():
        raise HTTPException(403, "허용되지 않은 관리자 요청입니다.")


def password_hash(password: str):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()
    return f"pbkdf2_sha256$600000${salt}${digest}"


def verify_password(password: str, encoded: str):
    try:
        algorithm, rounds, salt, digest = encoded.split("$")
        if algorithm != "pbkdf2_sha256" or not 100_000 <= int(rounds) <= 1_000_000:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds)).hex()
        return hmac.compare_digest(actual, digest)
    except (ValueError, TypeError):
        return False


def admin_key(token):
    return "admin:session:" + hashlib.sha256(token.encode()).hexdigest()


class AdminAuthService:
    def __init__(self, redis):
        self.redis = redis

    async def login(self, username, password, remote):
        configured_user = os.getenv("ADMIN_USERNAME", "")
        configured_hash = os.getenv("ADMIN_PASSWORD_HASH", "")
        if not configured_user or not configured_hash:
            raise HTTPException(503, "관리자 로그인 설정이 필요합니다.")
        rate_key = "admin:attempts:" + hashlib.sha256(remote.encode()).hexdigest()
        attempts = await self.redis.redis_client.incr(rate_key)
        if attempts == 1:
            await self.redis.redis_client.expire(rate_key, 900)
        if attempts > 10:
            raise HTTPException(429, "로그인 시도가 많습니다. 잠시 후 다시 시도해 주세요.")
        valid_password = await run_in_threadpool(verify_password, password, configured_hash)
        if not hmac.compare_digest(username.encode(), configured_user.encode()) or not valid_password:
            raise HTTPException(401, "관리자 아이디 또는 비밀번호를 확인해 주세요.")
        token = secrets.token_urlsafe(32)
        await self.redis.set(admin_key(token), configured_user, ex=ADMIN_TTL)
        return token

    async def current(self, token):
        username = await self.redis.get(admin_key(token)) if token else None
        if not username or username != os.getenv("ADMIN_USERNAME"):
            raise HTTPException(401, "관리자 로그인이 필요합니다.")
        return username


def get_admin_auth_service(redis: RedisRepository = Depends(get_redis_repository)):
    return AdminAuthService(redis)


async def require_admin(request: Request, service: AdminAuthService = Depends(get_admin_auth_service)):
    return await service.current(request.cookies.get(ADMIN_COOKIE))
