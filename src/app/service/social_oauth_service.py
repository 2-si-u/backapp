"""웹/앱 공통 OAuth 요청 상태와 앱 전용 일회용 코드·토큰 처리."""
import hashlib
import hmac
import json
import os
import re
import secrets
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlencode
from fastapi import HTTPException
from jose import jwt
from app.schema.auth_schema import JwtTokenDTO, SocialLoginRequestDTO
from app.schema.user_schema import UserClaimDTO
from app.util import jwt_token_util as tokens

FLOW_TTL = 600
CODE_TTL = 60
APP_REFRESH_TTL = 60 * 60 * 24 * 30
logger = logging.getLogger('uvicorn.error')


def auth_event(stage, **fields):
    # 코드·토큰·쿠키·이메일·전체 요청 URL은 기록하지 않습니다.
    logger.info('[모바일 인증] %s %s', stage, fields)


def validate_app_redirect(url):
    # 전체 URL 일치. Expo Go 터널이 바뀌면 명시적으로 다시 허용해야 합니다.
    allowed = {x.strip() for x in os.getenv('MOBILE_AUTH_REDIRECT_URLS', '').split(',') if x.strip()}
    try:
        parts = urlsplit(url)
    except ValueError as error:
        raise HTTPException(400, "올바른 앱 복귀 주소가 아닙니다.") from error
    if (url not in allowed or parts.scheme not in {'workspace','exp','exps'} or parts.query or parts.fragment
            or parts.username or parts.password or len(url) > 1000):
        auth_event('앱 복귀 주소 거부', exact_match=url in allowed,
                   supported_scheme=parts.scheme in {'workspace', 'exp', 'exps'})
        raise HTTPException(400, '허용되지 않은 앱 복귀 주소입니다.')
    return url


def verifier_matches(verifier, challenge):
    return bool(verifier and re.fullmatch(r'[A-Za-z0-9._~-]{43,128}', verifier)
                and hmac.compare_digest(hashlib.sha256(verifier.encode()).hexdigest(), challenge))


def flow_cookie(state):
    return 'social_oauth_' + state


def app_redirect_response(url, **params):
    from fastapi.responses import RedirectResponse
    response = RedirectResponse(url + '?' + urlencode(params))
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


class SocialOAuthService:
    def __init__(self, auth):
        self.auth = auth
        self.redis = auth.redis_repo

    async def begin(self, provider, app_redirect=None, challenge=None):
        if app_redirect:
            validate_app_redirect(app_redirect)
            if not challenge or not re.fullmatch(r'[0-9a-f]{64}', challenge):
                raise HTTPException(400, '앱 로그인 검증값이 필요합니다.')
        state, binding = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        await self.redis.set('social_oauth:' + state, json.dumps({
            'provider': provider, 'app_redirect': app_redirect, 'challenge': challenge,
            'binding': hashlib.sha256(binding.encode()).hexdigest(),
        }), ex=FLOW_TTL)
        return state, binding

    async def consume(self, provider, state, binding):
        if not state or not re.fullmatch(r'[A-Za-z0-9_-]{43}', state) or not binding:
            raise HTTPException(400, '로그인 요청이 만료되었거나 올바르지 않습니다. 다시 로그인해 주세요.')
        key = 'social_oauth:' + state
        raw = await self.redis.get(key)
        data = json.loads(raw) if raw else None
        if (not data or data['provider'] != provider or not hmac.compare_digest(
                data['binding'], hashlib.sha256(binding.encode()).hexdigest())):
            raise HTTPException(400, '로그인 요청을 확인하지 못했습니다. 다시 로그인해 주세요.')
        if not await self.redis.getdel(key):
            raise HTTPException(400, '이미 처리된 로그인 요청입니다.')
        return data

    async def app_result(self, user_params, flow):
        auth_event('회원 조회 시작')
        url = validate_app_redirect(flow['app_redirect'])
        social = SocialLoginRequestDTO.model_validate(user_params)
        user = await self.auth.user_service.get_user_by_email_and_provider(social.user_email, social.user_provider)
        if not user:
            pending = await self.auth.save_social_pending({**user_params, '_app_challenge': flow['challenge']})
            auth_event('첫 로그인: 추가정보 입력으로 앱 복귀')
            return app_redirect_response(url, pending_token=pending, user_email=social.user_email)
        if not user.user_status or user.user_deleted_at:
            auth_event('이용 불가 계정: 앱 복귀')
            return app_redirect_response(url, error='account_unavailable')
        # 코드가 교환되기 전에는 실제 로그인 토큰을 만들지 않습니다.
        code = secrets.token_urlsafe(32)
        await self.redis.set('app_login:' + code, json.dumps({
            'id': int(user.id), 'provider': social.user_provider.value, 'challenge': flow['challenge'],
        }), ex=CODE_TTL)
        auth_event('기존 회원: 일회용 코드 발급 후 앱 복귀')
        return app_redirect_response(url, login_code=code)

    async def exchange(self, code, verifier):
        key = 'app_login:' + code
        raw = await self.redis.get(key)
        data = json.loads(raw) if raw else None
        if not data or not verifier_matches(verifier, data['challenge']):
            raise HTTPException(401, '로그인 코드가 만료되었거나 올바르지 않습니다.')
        if not await self.redis.getdel(key):
            raise HTTPException(401, '이미 사용한 로그인 코드입니다.')
        await self.active_user(data['id'])
        claims = UserClaimDTO(id=data['id'], user_provider=data['provider'])
        pair = self.issue(claims)
        await self.redis.set('app_refresh:' + str(claims.id), pair.refresh_token, ex=APP_REFRESH_TTL)
        return pair

    async def active_user(self, user_id):
        try:
            user = await self.auth.user_service.get_user_by_id(user_id)
        except HTTPException as error:
            if error.status_code == 404:
                raise HTTPException(401, '다시 로그인해 주세요.') from error
            raise
        if not user.user_status:
            raise HTTPException(403, '이용할 수 없는 회원입니다.')

    @staticmethod
    def issue(claims, refresh=True):
        now = datetime.now(timezone.utc)
        base = claims.model_dump(mode='json')
        access = jwt.encode({**base, 'token_use': 'app_access', 'jti': secrets.token_hex(16),
                             'exp': now + timedelta(days=1)}, tokens.SECRET_KEY, algorithm=tokens.ALGORITHM)
        token = jwt.encode({**base, 'token_use': 'app_refresh', 'jti': secrets.token_hex(16),
                            'exp': now + timedelta(days=30)}, tokens.SECRET_KEY, algorithm=tokens.ALGORITHM) if refresh else None
        return JwtTokenDTO(access_token=access, refresh_token=token)

    async def refresh(self, token):
        try:
            payload = jwt.decode(token, tokens.SECRET_KEY, algorithms=[tokens.ALGORITHM])
            if payload.get('token_use') != 'app_refresh':
                raise ValueError('wrong token type')
            claims = UserClaimDTO.model_validate(payload)
        except Exception as error:
            raise HTTPException(401, '다시 로그인해 주세요.') from error
        saved = await self.redis.get('app_refresh:' + str(claims.id))
        if not saved or not hmac.compare_digest(saved, token):
            raise HTTPException(401, '로그인이 만료되었습니다.')
        await self.active_user(claims.id)
        return self.issue(claims, refresh=False)

    async def logout(self, claims, access):
        await self.auth.save_blacklisted_token(access)
        await self.redis.delete('app_refresh:' + str(claims.id))
