# 모바일 소셜 로그인 테스트용 ngrok 설정 (Expo Go)

## 왜 필요한가

카카오, 네이버, 구글은 로그인이 끝나면 **폰 브라우저**를 우리 백의 콜백 주소로 돌려보냅니다.
폰에서는 `localhost`가 폰 자신을 가리켜 접속할 수 없으므로, 내 PC의 백(`localhost:10000`)을
인터넷 주소로 열어 주는 ngrok이 필요합니다.

```
폰 → ngrok 주소(https) → 내 PC의 ngrok → 내 PC의 백(127.0.0.1:10000)
```

## 동작 방식

- 웹과 앱은 `app_redirect` 쿼리로 구분합니다.
  - 웹: `/auth/kakao` (쿠키를 심고 `FRONTEND_URL`로 이동)
  - 앱: `/auth/kakao?app_redirect=<앱 주소>` (앱 주소로 이동)
- 앱 주소는 백이 `state`와 함께 Redis에 저장했다가 콜백에서 꺼내 씁니다. 1회용이며 10분 뒤 만료됩니다.
- 이동 가능한 앱 주소는 `APP_REDIRECT_PREFIXES`(`workspace://`, `exp://`, `http://localhost:8081/`)로 제한합니다.
- 로그인 후 앱으로 돌아올 때 붙는 쿼리는 다음과 같습니다.
  - 기존 회원: `login_code` (앱이 `POST /auth/app/token`으로 토큰 교환)
  - 비회원: `pending_token`과 소셜 정보 (앱이 가입 화면으로 이동)
  - 취소/실패: `error` (`login_cancelled`, `token_failed`, `no_email`)
- Expo Go에서는 앱 복귀 주소가 `exp://<내 PC IP>:8081/--/`로 자동 생성됩니다.

## 1. ngrok 준비 (각자 1회)

1. https://dashboard.ngrok.com 에서 가입합니다. 구글이나 깃허브로 가입하면 빠릅니다.
2. 대시보드에서 **Localhost sharing**(로컬호스트 공유)을 고르고 두 가지를 확인합니다.
   - **Domains**: 무료 고정 도메인을 만듭니다. 예: `xxxx.ngrok-free.dev` (계정마다 1개)
   - **Your Authtoken**: 토큰을 복사합니다. **다른 사람에게 보내거나 커밋하면 안 됩니다.**
3. PowerShell에서 설치하고 토큰을 등록합니다.

   ```powershell
   winget install ngrok.ngrok
   ngrok config add-authtoken <내 토큰>
   ```

4. **버전을 확인합니다.** 오래된 버전은 인증이 거부됩니다(`ERR_NGROK_121`, 최소 3.30.0 필요).

   ```powershell
   ngrok version
   ngrok update
   ```

> 설치 직후 `ngrok`을 인식하지 못하면 터미널을 닫고 **새 터미널**을 열어 다시 시도하세요.

## 2. 내 백 설정 (`.env`)

웹은 기존 `localhost` 콜백을 그대로 쓰고, **앱용 콜백만 따로** 둡니다.
`<내도메인>`은 1번에서 받은 `xxxx.ngrok-free.dev`입니다.

```
GOOGLE_APP_REDIRECT_URI="https://<내도메인>/auth/google/callback"
KAKAO_APP_REDIRECT_URI="https://<내도메인>/auth/kakao/callback"
NAVER_APP_REDIRECT_URI="https://<내도메인>/auth/naver/callback"
```

- 웹용 `*_REDIRECT_URI`(`http://localhost:10000/...`)는 그대로 둡니다.
- `*_APP_REDIRECT_URI`가 없으면 웹용 값을 대신 사용합니다.
- 예시는 `.env.example`에 있습니다.

## 3. 소셜 콘솔에 Redirect URI 추가

기존 `localhost` 주소는 지우지 말고 아래를 **추가**합니다. 글자 하나(오타, 끝의 `/`)까지 같아야 합니다.

| 콘솔 | 위치 | 추가할 값 |
|---|---|---|
| 구글 | 승인된 **리디렉션 URI** (JavaScript 원본이 아님) | `https://<내도메인>/auth/google/callback` |
| 카카오 | Redirect URI | `https://<내도메인>/auth/kakao/callback` |
| 네이버 | Callback URL (**PC웹** 환경, 안드로이드/iOS 환경 추가 불필요) | `https://<내도메인>/auth/naver/callback` |

- 구글은 저장 후 반영에 몇 분 걸릴 수 있습니다.
- 개발 단계 앱은 **등록된 팀원 계정만** 로그인됩니다(카카오 팀원 관리, 네이버 멤버 관리, 구글 테스트 사용자).
- **네이버 Callback URL은 최대 5개**입니다. 팀원이 여럿이면 금세 가득 찰 수 있으니 팀에서 정리가 필요합니다.

## 4. 모바일 `.env`

```
EXPO_PUBLIC_BACKEND_URL="https://<내도메인>"
```

`localhost`나 PC의 IP가 아니라 위 주소여야 합니다. 바꾼 뒤에는 캐시를 지우고 다시 시작합니다.

```powershell
npx expo start -c
```

## 5. 실행 순서

1. 백을 켭니다.

   ```powershell
   uvicorn main:app --reload --port 10000
   ```

2. 다른 터미널에서 ngrok을 켭니다. **`localhost`가 아니라 `127.0.0.1`로 적습니다.**

   ```powershell
   ngrok http --domain=<내도메인> 127.0.0.1:10000
   ```

3. 폰 브라우저로 `https://<내도메인>/docs`가 열리는지 확인합니다.
   ngrok 경고 페이지가 뜨면 **Visit Site**를 누릅니다.
4. Expo Go로 앱을 열어 로그인합니다. 폰과 PC가 **같은 와이파이**여야 합니다.

## 막혔을 때 점검

| 증상 | 원인과 해결 |
|---|---|
| ngrok 터널은 열렸는데 `502` | 백이 꺼져 있거나 주소가 `localhost`로 되어 있음. 백을 켜고 `127.0.0.1:10000`으로 실행 |
| 소셜 로그인 후 `redirect_uri_mismatch` | 콘솔에 등록한 주소가 다름. 위 3번 값을 그대로 복사해서 확인 |
| 로그인 후 앱이 안 열리고 백지 | 앱 코드가 최신이 아님. Expo Go를 완전히 종료하고 `npx expo start -c`로 재시작 |
| 로그인 시 `localhost` 연결 거부 | 로그인이 웹으로 취급된 경우. 콜백 주소를 새로고침하지 말고 앱에서 새로 로그인 |
| 로그인 시간 만료 안내(400) | 같은 콜백 주소를 다시 열었음(1회용). 앱에서 새로 로그인 |
| 카카오/네이버가 로그인 화면 없이 바로 넘어감 | 폰 브라우저에 로그인 쿠키가 남아 있음. 브라우저에서 로그아웃하거나 사이트 데이터 삭제 |
| 같은 요청이 가끔 멈춤 | VS Code 포트 포워딩 같은 터널에서 생기는 현상. ngrok으로 바꾸면 해결 |

## 참고

- 팀원이 각자 백을 돌리면 사람마다 ngrok 도메인과 콘솔 등록이 필요해 Redirect URI가 빠르게 늘어납니다
  (특히 네이버 5개 제한). 백 한 곳과 ngrok 하나를 공유하거나 백을 서버에 배포하면 관리가 쉽습니다.
- 개발 빌드나 배포 앱에서는 앱 복귀 주소가 `workspace://`로 바뀌며, 백은 따로 수정할 필요가 없습니다.
- 토큰, 시크릿 값, `.env` 파일은 팀원에게 전달하거나 커밋하지 마세요.
