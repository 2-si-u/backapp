"""실제 OAuth/DB/Redis 없이 웹·앱 로그인 전체 계약을 검증합니다."""
import hashlib
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import urlsplit, parse_qs
from fastapi import FastAPI, Depends
from fastapi.testclient import TestClient
from app.api.auth_api import router
from app.api.user_api import router as users_router
from app.service.auth_service import get_auth_service
from app.service.user_service import get_user_service
from app.service.social_oauth_service import SocialOAuthService
from app.schema.auth_schema import JwtTokenDTO


class MemoryRedis:
    def __init__(self): self.values = {}; self.ttls = {}
    async def set(self, key, value, ex=3600): self.values[key] = value; self.ttls[key] = ex
    async def get(self, key): return self.values.get(key)
    async def getdel(self, key): return self.values.pop(key, None)
    async def delete(self, key): self.values.pop(key, None)


class MobileLoginTests(unittest.TestCase):
    def setUp(self):
        self.redirect = 'exp://team.example.exp.direct/--/'
        self.verifier = 'v' * 64
        self.challenge = hashlib.sha256(self.verifier.encode()).hexdigest()
        env = {'MOBILE_AUTH_REDIRECT_URLS': self.redirect}
        for name in ['GOOGLE','KAKAO','NAVER']:
            for key in ['AUTH_URL','TOKEN_URL','USERINFO_URL']:
                env[name+'_'+key] = 'https://provider.invalid/'+key.lower()
            env[name+'_CLIENT_ID'] = 'test-client'
            env[name+'_REDIRECT_URI'] = 'https://testserver/auth/'+name.lower()+'/callback'
            env[name+'_WEB_REDIRECT_URI'] = ''
            env[name+'_MOBILE_REDIRECT_URI'] = ''
        self.env = patch.dict(os.environ, env); self.env.start()
        self.key = patch('app.util.jwt_token_util.SECRET_KEY','mobile-test-key'); self.key.start()
        self.alg = patch('app.util.jwt_token_util.ALGORITHM','HS256'); self.alg.start()
        self.front = patch('app.api.auth_api.FRONTEND_URL','http://web.invalid'); self.front.start()
        self.redis = MemoryRedis()
        self.profile = SimpleNamespace(id=7,user_status=True,user_deleted_at=None,user_email='test@example.invalid',user_provider='KAKAO')
        self.users = SimpleNamespace(get_user_by_email_and_provider=AsyncMock(return_value=self.profile),
            get_user_by_id=AsyncMock(return_value=self.profile),join=AsyncMock())
        self.auth = SimpleNamespace(redis_repo=self.redis,user_service=self.users,
            is_blacklisted_token=AsyncMock(return_value=False),save_blacklisted_token=AsyncMock(),
            social_login_or_none=AsyncMock(return_value=JwtTokenDTO(access_token='web-access',refresh_token='web-refresh')))
        async def save_pending(data):
            await self.redis.set('pending-key',json.dumps(data)); return 'pending-key'
        async def read_pending(key):
            data=await self.redis.get(key); return json.loads(data) if data else None
        self.auth.save_social_pending=save_pending
        self.auth.get_social_pending=read_pending
        self.auth.delete_social_pending=self.redis.delete
        self.identity=patch('app.api.auth_api.provider_identity',new=AsyncMock(return_value={
            'user_email':'test@example.invalid','user_provider':'KAKAO','user_provider_id':'provider-7'}));self.identity_mock=self.identity.start()
        app=FastAPI();app.include_router(router,prefix='/auth')
        app.dependency_overrides[get_auth_service]=lambda:self.auth
        app.dependency_overrides[get_user_service]=lambda:self.users
        self.client=TestClient(app,base_url='https://testserver',follow_redirects=False)

    def tearDown(self):
        self.client.close()
        for item in [self.env,self.key,self.alg,self.front,self.identity]:item.stop()

    def begin(self,provider='kakao',mobile=True):
        params={'app_redirect':self.redirect,'code_challenge':self.challenge} if mobile else {}
        r=self.client.get('/auth/'+('app/' if mobile else '')+provider,params=params)
        self.assertEqual(r.status_code,307)
        r=self.client.get(r.headers['location'])
        self.assertEqual(r.status_code,307)
        return parse_qs(urlsplit(r.headers['location']).query)['state'][0]

    def complete(self,provider='kakao',mobile=True,**params):
        state=self.begin(provider,mobile)
        r=self.client.get('/auth/'+provider+'/callback',params={'state':state,'code':'provider-code',**params})
        return r,state

    def exchange(self,code,verifier=None):
        return self.client.post('/auth/app/token',json={'login_code':code,'code_verifier':verifier or self.verifier})

    def test_all_providers_mobile_and_web_finish_differently(self):
        for provider in ['kakao','naver','google']:
            with self.subTest(provider=provider):
                r,_=self.complete(provider)
                self.assertEqual(r.status_code,307)
                self.assertTrue(r.headers['location'].startswith(self.redirect+'?login_code='))
                self.assertNotIn('access_token',r.headers['location'])
                self.assertNotIn('access_token=',r.headers.get('set-cookie',''))
                r,_=self.complete(provider,mobile=False)
                self.assertEqual(r.headers['location'],'http://web.invalid')
                self.assertIn('access_token=web-access',r.headers['set-cookie'])

    def test_web_without_app_parameters_has_state(self):
        state=self.begin(mobile=False)
        self.assertTrue(state)
        self.assertEqual(self.redis.ttls['social_oauth:'+state],600)

    def test_web_localhost_cookie_and_mobile_tunnel_callbacks_are_separate(self):
        from app.api.auth_api import provider_config
        for provider in ['kakao', 'naver', 'google']:
            web_callback = 'http://localhost:10000/auth/'+provider+'/callback'
            with self.subTest(provider=provider), patch.dict(os.environ, {
                provider.upper()+'_WEB_REDIRECT_URI': web_callback,
            }), TestClient(self.client.app, base_url='http://localhost:10000', follow_redirects=False) as web:
                start = web.get('/auth/'+provider)
                self.assertEqual(urlsplit(start.headers['location']).netloc, 'localhost:10000')
                authorize = web.get(start.headers['location'])
                params = parse_qs(urlsplit(authorize.headers['location']).query)
                self.assertEqual(params['redirect_uri'], [web_callback])
                complete = web.get(web_callback, params={'state':params['state'][0], 'code':'provider-code'})
                self.assertEqual(complete.status_code, 307)
                self.assertEqual(web.cookies.get('access_token'), 'web-access')
                self.identity_mock.assert_awaited_with(provider, 'provider-code', params['state'][0], mobile=False)
                app_start = web.get('/auth/app/'+provider, params={
                    'app_redirect':self.redirect, 'code_challenge':self.challenge,
                })
                self.assertEqual(urlsplit(app_start.headers['location']).netloc, 'testserver')
                self.assertEqual(provider_config(provider, mobile=True)['REDIRECT_URI'],
                                 'https://testserver/auth/'+provider+'/callback')

    def test_state_is_bound_to_provider_browser_and_one_use(self):
        state=self.begin()
        self.assertEqual(self.client.get('/auth/naver/callback',params={'state':state,'code':'x'}).status_code,400)
        with TestClient(self.client.app,base_url='https://testserver',follow_redirects=False) as stranger:
            self.assertEqual(stranger.get('/auth/kakao/callback',params={'state':state,'code':'x'}).status_code,400)
        self.assertEqual(self.client.get('/auth/kakao/callback',params={'state':state,'code':'x'}).status_code,307)
        self.assertEqual(self.client.get('/auth/kakao/callback',params={'state':state,'code':'x'}).status_code,400)

    def test_missing_expired_or_forged_state_is_rejected_before_provider_call(self):
        for state in ['', 'x'*43]:
            self.assertEqual(self.client.get('/auth/kakao/callback',params={'state':state,'code':'x'}).status_code,400)
        state=self.begin();self.redis.values.pop('social_oauth:'+state)
        self.assertEqual(self.client.get('/auth/kakao/callback',params={'state':state,'code':'x'}).status_code,400)
        self.identity_mock.assert_not_awaited()

    def test_exact_redirect_allowlist_and_challenge_required(self):
        for redirect in ['https://evil.invalid','workspace://wrong','exp://team.example.exp.direct.evil/--/',self.redirect+'?x=y']:
            self.assertEqual(self.client.get('/auth/app/kakao',params={'app_redirect':redirect,'code_challenge':self.challenge}).status_code,400)
        self.assertEqual(self.client.get('/auth/app/kakao',params={'app_redirect':self.redirect}).status_code,422)

    def test_login_code_is_short_lived_one_use_and_bound_to_app(self):
        r,_=self.complete();code=parse_qs(urlsplit(r.headers['location']).query)['login_code'][0]
        self.assertEqual(self.redis.ttls['app_login:'+code],60)
        self.assertEqual(self.exchange(code,'wrong'*13).status_code,401)
        pair=self.exchange(code)
        self.assertEqual(pair.status_code,200)
        self.assertTrue(pair.json()['data']['access_token'])
        self.assertEqual(pair.headers['cache-control'],'no-store')
        self.assertEqual(self.exchange(code).status_code,401)
        self.assertIn('app_refresh:7',self.redis.values)
        self.auth.social_login_or_none.assert_not_awaited()

    def test_expired_code_cannot_be_exchanged(self):
        r,_=self.complete();code=parse_qs(urlsplit(r.headers['location']).query)['login_code'][0]
        self.redis.values.pop('app_login:'+code)
        self.assertEqual(self.exchange(code).status_code,401)

    def test_new_member_returns_to_app_then_submits_actual_join_payload(self):
        self.users.get_user_by_email_and_provider.return_value=None
        r,_=self.complete();params=parse_qs(urlsplit(r.headers['location']).query)
        self.assertEqual(params['pending_token'],['pending-key'])
        payload={'pending_token':'pending-key','user_name':'검사','user_nickname':'new-member','user_phone':'01000000000',
                 'user_birth':'1990-01-01','agree_terms':True,'agree_health_data':True,'code_verifier':self.verifier}
        for bad in [None,'wrong'*13]:
            response=self.client.post('/auth/social/join',json={**payload,'code_verifier':bad})
            self.assertEqual(response.status_code,401)
        self.users.join.assert_not_awaited()
        response=self.client.post('/auth/social/join',json=payload)
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.json()['success'])
        self.users.join.assert_awaited_once()
        created=self.users.join.await_args.args[0]
        self.assertEqual(created.user_provider_id,'provider-7')
        self.assertIsNone(self.redis.values.get('pending-key'))
        self.assertEqual(self.client.post('/auth/social/join',json=payload).status_code,400)

    def test_new_web_member_redirects_to_onboarding_and_joins_without_app_verifier(self):
        self.auth.social_login_or_none.return_value = None
        response, _ = self.complete(mobile=False)
        target = urlsplit(response.headers['location'])
        self.assertEqual(target.netloc, 'web.invalid')
        self.assertEqual(target.path, '/onboarding')
        params = parse_qs(target.query)
        self.assertEqual(params['pending_token'], ['pending-key'])
        self.assertEqual(params['user_provider'], ['KAKAO'])
        self.assertNotIn('access_token=', response.headers.get('set-cookie', ''))
        self.assertNotIn('_app_challenge', json.loads(self.redis.values['pending-key']))
        result = self.client.post('/auth/social/join', json={
            'pending_token':params['pending_token'][0], 'user_name':'검사',
            'user_nickname':'new-web-member', 'user_phone':'01000000000',
            'user_birth':'1990-01-01', 'agree_terms':True, 'agree_health_data':True,
        })
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json()['success'])

    def test_join_failure_keeps_pending_for_retry(self):
        self.users.get_user_by_email_and_provider.return_value=None
        self.complete()
        from fastapi import HTTPException
        self.users.join.side_effect=HTTPException(409,'중복 닉네임')
        payload={'pending_token':'pending-key','user_name':'검사','user_nickname':'new-member','user_phone':'01000000000',
                 'user_birth':'1990-01-01','agree_terms':True,'agree_health_data':True,'code_verifier':self.verifier}
        self.assertEqual(self.client.post('/auth/social/join',json=payload).status_code,409)
        self.assertIn('pending-key',self.redis.values)
        self.users.join.side_effect=None
        self.assertEqual(self.client.post('/auth/social/join',json=payload).status_code,200)

    def test_cancel_and_provider_error_return_to_correct_client(self):
        r,_=self.complete(error='access_denied')
        self.assertIn('error=login_cancelled',r.headers['location'])
        r,_=self.complete(mobile=False,error='access_denied')
        self.assertEqual(r.headers['location'],'http://web.invalid/login')
        self.identity_mock.side_effect=ValueError('bad upstream')
        r,_=self.complete()
        self.assertIn('error=login_failed',r.headers['location'])

    def test_refresh_logout_and_protected_bearer_requests(self):
        from app.dependency.auth_dependency import get_current_user
        @self.client.app.get('/protected')
        async def protected(claims=Depends(get_current_user)):
            return {'id':claims.id}
        r,_=self.complete();code=parse_qs(urlsplit(r.headers['location']).query)['login_code'][0]
        pair=self.exchange(code).json()['data']
        headers={'Authorization':'Bearer '+pair['access_token']}
        self.assertEqual(self.client.get('/protected',headers=headers).json(),{'id':7})
        self.assertEqual(self.client.get('/protected',headers={'Authorization':'Bearer '+pair['refresh_token']}).status_code,401)
        refreshed=self.client.post('/auth/app/refresh',json={'refresh_token':pair['refresh_token']})
        self.assertEqual(refreshed.status_code,200)
        self.assertTrue(refreshed.json()['data']['access_token'])
        self.assertEqual(self.client.post('/auth/app/refresh',json={'refresh_token':pair['access_token']}).status_code,401)
        self.assertEqual(self.client.post('/auth/app/logout',headers=headers).status_code,200)
        self.auth.save_blacklisted_token.assert_awaited_once_with(pair['access_token'])
        self.assertEqual(self.client.post('/auth/app/refresh',json={'refresh_token':pair['refresh_token']}).status_code,401)
        self.auth.is_blacklisted_token.return_value=True
        self.assertEqual(self.client.get('/protected',headers=headers).status_code,401)

    def test_inactive_user_cannot_finish_login(self):
        self.profile.user_status=False
        r,_=self.complete()
        self.assertIn('error=account_unavailable',r.headers['location'])
        self.assertFalse(any(k.startswith('app_login:') for k in self.redis.values))


if __name__=='__main__':unittest.main()
