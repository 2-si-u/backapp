# 다른 산모 검색·기록 열람 권한 · 11단계

## 화면
- 의료진 왼쪽 메뉴 `산모 조회`(`/directory`). 기본 화면은 본인의 담당 산모와 유효한 열람 승인을 받은 임신을 등록 최신순으로 10건씩 표시합니다.
- 이름 전체 또는 임신 ID가 정확히 일치하면 병원과 담당 여부에 관계없이 검색합니다. `임신 중`과 `임신 종료` 필터는 담당 또는 유효한 열람 승인 범위에만 적용하며 검색어와 함께 사용할 수 있습니다.
- 목록 이름은 일부 가립니다. 연락처·태명·주수·예정일·검진 내용은 반환하지 않습니다. 비담당·미승인 검색 결과에는 임신 상태를 표시하지 않습니다.
- 의료진이 목적을 입력하여 요청하고 산모가 마이페이지 → `검진 기록 열람 승인`(`/pregnancies/record-access`)에서 수락/반려합니다.
- 산모는 승인 시점부터 1일/7일/30일 중 허용 기간을 고릅니다. 기본 선택은 1일입니다.
- 승인 후 `공유 검진 기록` 화면에서 해당 임신의 모든 작성 의료진 기록, 검사 결과, 현재 버전의 예측·소견, 정정 이력을 읽기 전용으로 확인합니다.
- 담당 산모 연결과 열람 승인은 별개입니다. 열람 승인으로 담당 목록이나 의료진-임신 연결을 만들지 않습니다.
- 산모는 승인 철회와 최근 기록 조회 시각을 확인할 수 있습니다. 의료진은 대기 중인 본인 요청을 취소할 수 있습니다.

## 열람 범위와 권한
범위 버전은 `CLINICAL_RECORDS_V1`입니다. 이름과 해당 임신의 검진 입력값·검사 결과·정정 이력·예측 결과·의료진 소견을 허용합니다. 허용 기간에 추가·정정된 기록도 포함됩니다.

- 다른 임신(같은 산모의 첫째/둘째 포함)으로 승인이 확장되지 않습니다.
- 증상 일지·보호자 연락처·방문 일정은 포함하지 않습니다. 9단계 공유 설정과 기존 담당 권한을 그대로 유지합니다.
- 승인·담당 연결이 있어도 타 의료진이 작성한 검진 정정이나 소견 변경은 허용하지 않습니다. 기존 작성자 확인을 우회하는 쓰기 경로가 없습니다.
- 과거 임신도 산모가 별도로 승인하면 검진 기록을 열람할 수 있습니다.
- 미승인·만료·철회된 요청은 모든 기록 조회 API에서 차단합니다. 의료진 자격 상태·산모 계정 상태도 매번 확인합니다.
- 보호자 연결의 열람 범위가 ALL이어도 산모 대신 의료진의 열람을 승인하거나 철회할 수 없습니다.
- 기존 회원가입 건강정보 처리 동의를 불특정 의료진에게 전체 기록을 공개하는 권한으로 사용하지 않습니다.
- 범위를 바꿀 때는 새 scope_version이 필요합니다. 모르는 범위 버전은 승인·조회하지 않습니다.

공유 화면의 병원은 작성 의료진의 **현재 등록 병원명**입니다. 기존 검진에 당시 소속 병원 스냅샷이 없으므로 실제 검사 당시 병원으로 단정하지 않습니다.

## DB / ERD
기존 기록·연결 컬럼 변경 없이 두 테이블을 추가했습니다.

### clinical_record_access
| 컬럼 | 용도 |
| --- | --- |
| id | BIGINT PK identity |
| pregnancy_id / doctor_id | 대상 임신·요청 의료진 FK |
| status | PENDING / APPROVED / REJECTED / CANCELLED / REVOKED / EXPIRED |
| scope_version | CLINICAL_RECORDS_V1 |
| purpose | 의료진이 입력한 열람 목적 |
| requested_at | 요청 시각 |
| decided_at / decided_by | 결정 시각·산모 users FK. 의료진의 대기 요청 취소는 decided_by=NULL |
| decision_note | 산모 확인·반려 내용 |
| expires_at / revoked_at | 허용 기한·철회 시각 |
| submission_key / payload_hash | UUID 재시도 중복 방지·내용 확인 |

- `(doctor_id, submission_key)` 고유 제약.
- `(pregnancy_id, doctor_id)`는 PENDING/APPROVED 행에 대해 부분 고유 인덱스. 중복 열린 요청을 막습니다.
- 시간상 만료는 DB status가 아직 APPROVED여도 EXPIRED로 응답하고 접근을 차단합니다. 재요청 시 기존 행을 EXPIRED로 바꾸고 새 요청을 만듭니다.

### clinical_record_access_events
성공한 열람의 access_id, doctor_id, pregnancy_id, record_id(nullable), action(LIST/DETAIL/HISTORY), occurred_at을 저장합니다. 기록 내용 자체를 로그에 복제하지 않습니다. 검색·실패 요청의 별도 보안 로그 화면은 이번 범위가 아닙니다.

로컬 DB 적용 완료. 다른 환경의 기존 DB 변경 시 다음 사항을 확인합니다.
과거 DB 이관 파일은 정리 전 Git 이력에 보관되어 있습니다. 새 DB의 테이블은 서버 시작 시 ORM으로 생성됩니다. 기존 DB의 컬럼·제약 변경과 데이터 변환은 자동 적용되지 않으므로 해당 도입 시점의 이관 내용을 확인해야 합니다.
재실행 가능하며 기존 데이터에 승인·담당 연결을 자동 부여하지 않습니다.

## API
의료진 접두사 `/doctors/auth/workspace`:
- GET `/directory?query={이름전체또는임신ID}&pregnancy_status={active|ended}&page=1&page_size=10`: 검색어와 상태는 선택 사항. 최대 20건씩, 활성 계정만 반환. 담당이나 유효한 열람 승인이 없으면 결과의 `pregnancy_status`는 `null`.
- POST `/directory/{pregnancyId}/access-requests`: submission_key, purpose. 실제 승인 세션의 의료진으로 요청.
- POST `/directory/{pregnancyId}/access-requests/{accessId}/cancel`: 본인의 대기 요청 취소.
- GET `/directory/{pregnancyId}/records`: 승인된 임신의 목록, 20건씩.
- GET `/directory/{pregnancyId}/records/{recordId}`: 해당 임신의 기록 1건과 원 작성자의 최신 버전 소견.
- GET `/directory/{pregnancyId}/records/{recordId}/history`: 원본·정정 이력, 10건씩, 최대 20건.

산모 접두사 `/pregnancies`:
- GET `/record-access-requests?page=1`: 본인 명의 임신의 요청·현재 승인·이력. 대기/유효 승인을 먼저 표시하고 20건씩 페이지 이동(최대 50건).
- POST `/{pregnancyId}/record-access-requests/{accessId}/decision`: decision APPROVED/REJECTED, duration_days 1/7/30, note.
- POST `/{pregnancyId}/record-access-requests/{accessId}/revoke`: 본인의 유효 승인 철회.

요청·결정·철회는 임신 → 승인 행 순서로 잠급니다. 열람은 승인 행에 공유 잠금을 잡고 데이터·접근 로그를 처리한 뒤 해제합니다. 철회가 완료된 후 들어온 새 조회는 차단됩니다. 이미 브라우저에서 본 내용을 원격 삭제하는 실시간 기능은 없으며 화면에도 다음 조회부터 차단됨을 안내합니다.

개별 기록·이력은 기록의 pregnancy_id를 추가로 검사합니다. 조회 승인이 기존 담당/작성자 권한을 약하게 만들지 않도록 읽기 경로를 분리했습니다. 변이 API에는 Origin 검사를 적용하고 모든 조회는 no-store입니다.

## 검증
- 의료진 관련 단위 테스트 95개 통과.
- 합성 데이터 실제 API: 검색 정확 일치·마스킹·빈 검색 차단, 승인 전 데이터 차단, 산모 소유권/보호자 대리 승인 차단, Origin·중복 요청·반려·취소, 승인 기간·만료·재요청·철회, 임신별 격리, 타 작성자 원본/정정/소견 열람, 수정 API 거부, 담당 연결 불변, 조회 로그·페이지 이동 검증.
- 브라우저: A병원 의료진의 B병원 기록 열람 요청 → 산모 7일 승인 → 읽기 전용 검진·v1 이력 조회 → 산모 철회 → 재조회 차단, 최근 조회 시각 표시 확인.
- 합성 계정·열람 승인·로그·검진·정정 이력은 검증 후 삭제합니다. 실제 회원의 기록을 열거나 설정을 바꾸지 않습니다.

## 요청한 개발 범위 종료
7~11단계의 방문 일정, 임신 종료, 공유 정보 조회, 기록 정정, 다른 산모 열람 권한 연결을 완료했습니다. 실제 모델 학습·추론 연결은 진행하지 않았습니다.

별도 범위로 남아 있는 기존 산모 증상 작성 UI, 보호자 연결 생성/승인 UI 등까지 완성됐다는 뜻은 아닙니다. 이번에는 해당 DB 데이터가 존재할 때 의료진 쪽 조회와 권한 흐름을 연결했습니다.
