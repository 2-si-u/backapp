"""로컬 운영 관리자 인증. 비밀번호 해시는 서버 환경변수에만 둡니다."""
import hashlib
import hmac
import os
import secrets
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.infrastructure.postgresql import get_postgresql_db
from app.model.admin_account_model import AdminAccount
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
    def __init__(self, redis, db: AsyncSession | None = None):
        self.redis = redis
        self.db = db

    async def login(self, username, password, remote):
        configured_user = os.getenv("ADMIN_USERNAME", "")
        configured_hash = os.getenv("ADMIN_PASSWORD_HASH", "")
        account = None
        if self.db is not None:
            account = await self.db.scalar(select(AdminAccount).where(AdminAccount.username == username, AdminAccount.is_active.is_(True)))
        if not account and (not configured_user or not configured_hash):
            raise HTTPException(503, "관리자 로그인 설정이 필요합니다.")
        # IP 와 아이디 두 기준으로 센다. 여러 IP 에서 한 계정을 노리는 시도와, 한 IP 에서 여러 계정을 도는 시도를 모두 막는다.
        rate_keys = ["admin:attempts:" + hashlib.sha256(remote.encode()).hexdigest(),
                     "admin:attempts:user:" + hashlib.sha256(username.lower().encode()).hexdigest()]
        for rate_key in rate_keys:
            attempts = await self.redis.redis_client.incr(rate_key)
            if attempts == 1:
                await self.redis.redis_client.expire(rate_key, 900)
            if attempts > 10:
                raise HTTPException(429, "로그인 시도가 많습니다. 잠시 후 다시 시도해 주세요.")
        if account:
            valid = await run_in_threadpool(verify_password, password, account.password_hash)
            session_user = account.username
        else:
            valid = await run_in_threadpool(verify_password, password, configured_hash)
            valid = valid and hmac.compare_digest(username.encode(), configured_user.encode())
            session_user = configured_user
        if not valid:
            raise HTTPException(401, "관리자 아이디 또는 비밀번호를 확인해 주세요.")
        for rate_key in rate_keys:  # 성공한 로그인은 실패 횟수에 쌓이지 않게 한다
            await self.redis.delete(rate_key)
        token = secrets.token_urlsafe(32)
        await self.redis.set(admin_key(token), session_user, ex=ADMIN_TTL)
        return token

    async def current(self, token):
        username = await self.redis.get(admin_key(token)) if token else None
        if not username:
            raise HTTPException(401, "관리자 로그인이 필요합니다.")
        return username

    async def role_of(self, username):
        """관리자 역할. 환경변수 계정은 SUPER, 비활성·없는 계정은 None."""
        if username == os.getenv("ADMIN_USERNAME"):
            return "SUPER"
        if self.db is None:
            return None
        return await self.db.scalar(select(AdminAccount.role).where(AdminAccount.username == username, AdminAccount.is_active.is_(True)))

    async def is_super(self, username):
        return await self.role_of(username) == "SUPER"


def get_admin_auth_service(redis: RedisRepository = Depends(get_redis_repository), db: AsyncSession = Depends(get_postgresql_db)):
    return AdminAuthService(redis, db)


async def require_admin(request: Request, service: AdminAuthService = Depends(get_admin_auth_service)):
    return await service.current(request.cookies.get(ADMIN_COOKIE))


# 역할별 권한. "*" 는 모든 권한입니다.
ROLE_PERMS = {
    "SUPER": {"*"},
    "REVIEWER": {"read", "doctor:write"},
    "OPERATOR": {"read", "report:write", "member:write", "hospital:write", "shop:write", "record:write"},
    "AUDITOR": {"read"},
}


def require_perm(perm: str):
    async def dependency(request: Request, service: AdminAuthService = Depends(get_admin_auth_service)):
        token = request.cookies.get(ADMIN_COOKIE)
        username = await service.current(token)
        perms = ROLE_PERMS.get(await service.role_of(username) or "", set())
        if not perms:  # 비활성화되거나 삭제된 계정: 남아 있는 세션도 폐기
            await service.redis.delete(admin_key(token))
            raise HTTPException(401, "관리자 로그인이 필요합니다.")
        if "*" not in perms and perm not in perms:
            raise HTTPException(403, "이 작업을 수행할 권한이 없습니다.")
        return username
    return dependency
