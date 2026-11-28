# 의료진 연결 요청 (4단계)

## 흐름

산모가 앱에서 승인된 의료진을 검색 → 본인의 진행 중인 임신으로 요청 → 의료진 수락 또는 거절 → 수락된 임신만 담당 목록에 표시합니다. 코드 발급·입력은 사용하지 않습니다.

같은 산모의 첫째 임신과 둘째 임신은 별도 연결입니다. 기존 의료진은 새 임신에 대한 요청을 수락하기 전에는 새 임신을 볼 수 없습니다. 종료된 임신은 해당 임신의 기존 담당 목록에서 관리 종료로 구분합니다.

## DB 변경

`python scripts/migrate_patient_requests.py`

- 기존 코드와 코드 만료일: nullable로 변경, 이전 값 보존
- 승인일: 요청 대기 중에는 null
- `preg_care_link_requested_at`: 요청 시각 추가
- `preg_care_link_request_status`: PENDING / APPROVED / REJECTED / REVOKED
- 기존 bool은 호환성을 위해 유지, 새 요청은 false, 수락 시 true
- 기존 활성 연결은 APPROVED, 해제 연결은 REVOKED로 이전
- 재실행 가능하며 기존 요청·연결을 삭제하지 않음

## API

일반 회원 쿠키 인증:

- GET `/pregnancies/doctors?query=`: 승인된 의료진 검색 (최대 30명)
- POST `/pregnancies/{pregnancy_id}/care-requests`: `{ "doctor_id": 1 }`

의료진 쿠키 인증 및 자격 승인:

- GET `/doctors/auth/workspace/connections`: 본인의 연결 요청과 담당 임신 목록
- POST `/doctors/auth/workspace/requests/{id}/decision`: `{ "decision": "APPROVED" }` 또는 REJECTED

새 요청은 본인의 진행 중인 임신만 가능하며 요청 상태·산모 ID를 임의로 지정할 수 없습니다. 임신 행 잠금으로 동시 중복 요청을 차단합니다. 요청 처리 시 의료진 소유권과 PENDING 상태를 확인하고, 같은 요청을 중복 처리하지 않습니다. 수락 전에 산모 전화번호·검진 기록을 응답하지 않습니다.

## 이번 단계의 범위

의료진 프론트의 연결 요청·담당 목록·기본 임신 정보만 실제 API에 연결했습니다. 샘플 산모/검진/예약 데이터와 코드 연결 UI를 제거했습니다. 프로필은 로그인 세션의 실제 값만 표시합니다.

일반 사용자 프론트의 의료진 검색·요청 화면은 아직 연결하지 않았습니다. 사용자 프론트 담당자는 위 API를 사용하면 됩니다.

검진·예약·증상·보호자 연락처·위험도 조회, 연결 해제, 임신 종료 처리는 후속 단계입니다. 실제 조회 전에는 데이터가 없다고 단정하지 않고 연결 예정으로 표시합니다. 화면 입력으로 진료 기록이 DB에 저장된 것처럼 처리하지 않습니다.

## 검증

`PYTHONPATH=src python -m unittest discover -s tests -p 'test_doctor*.py' -q`

기존 의료진 인증 테스트와 요청 스키마, 승인 제한, 다른 의료진 요청 처리 거부, 중복 판정, 임신 종료 및 주수 계산을 검증합니다. 별도 합성 계정으로 실제 DB/Redis/API와 브라우저 수락·관리 목록 분리를 확인합니다. 테스트 계정과 연결은 검증 후 제거합니다.
