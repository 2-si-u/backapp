# 의료진 방문 일정 · 7단계

## 화면
- 담당 산모: `현재 임신` / `이전 임신`. 임신마다 행을 구분하며 같은 산모의 다음 임신을 자동 연결하지 않습니다.
- 이전 임신: 종료일, 출산 완료(`BIRTH`) 또는 임신 종료 상태 표시. 종료일이나 날짜 기준이 없으면 주수를 추정하지 않습니다.
- 산모 상세 `/patients/{pregnancyId}/appointments`: 등록, 조회, 수정, 취소. 방문 예정 / 지난 일정 / 취소 분류, 20건씩 페이지 이동.
- 개요: 가장 가까운 다음 일정. 대시보드: 한국 시간 오늘의 일정 최대 20건과 전체 건수.
- 검진 입력과 방문 일정은 별도로 저장합니다. 진료실 가용 시간 조회나 병원 예약 확정 기능은 아닙니다.

## DB 변경
기존 `reservations` 테이블과 기존 행을 유지합니다. 기존 nullable doctor_id, pregnancy_id도 유지합니다.

| 추가 컬럼 | 타입 / 용도 |
| --- | --- |
| reservation_status | VARCHAR(16), SCHEDULED / CANCELLED, 기본 SCHEDULED |
| reservation_memo | TEXT, 기본 빈 문자열 |
| reservation_version | INTEGER, 기본 1, 수정·취소 충돌 방지 |
| reservation_created_at | TIMESTAMPTZ, 기본 now() |
| reservation_updated_at | TIMESTAMPTZ, 기본 now() |
| reservation_cancelled_at | TIMESTAMPTZ nullable, 취소 시각 |
| submission_key | VARCHAR(36) nullable, 저장 요청 UUID |
| payload_hash | VARCHAR(64) nullable, 동일 요청 내용 확인 |

`doctor_id + submission_key` 고유 인덱스와 의료진·임신·일시 조회 인덱스를 추가합니다. 기존 행의 생성·수정 시각은 마이그레이션 시각으로 초기화되므로 실제 최초 등록 시각으로 해석하면 안 됩니다.

로컬 DB 적용 완료. 다른 DB에서는 해당 환경에서 실행:
과거 DB 이관 파일은 정리 전 Git 이력에 보관되어 있습니다. 새 DB의 테이블은 서버 시작 시 ORM으로 생성됩니다. 기존 DB의 컬럼·제약 변경과 데이터 변환은 자동 적용되지 않으므로 해당 도입 시점의 이관 내용을 확인해야 합니다.
재실행 가능하며 기존 행을 삭제하지 않습니다. `create_all`만으로 기존 테이블 컬럼이 변경되지는 않습니다.

## API
모든 경로의 접두사: `/doctors/auth/workspace`.

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| GET | /pregnancies/{id}/appointments | scope=upcoming/past/cancelled, page>=1, page_size=1..50 |
| POST | /pregnancies/{id}/appointments | submission_key, scheduled_at, title, memo |
| PUT | /pregnancies/{id}/appointments/{appointmentId} | expected_version, scheduled_at, title, memo |
| POST | /pregnancies/{id}/appointments/{appointmentId}/cancel | expected_version |
| GET | /appointments/today | 한국 시간 오늘의 본인 담당 임신 일정 |

- 승인된 실제 의료진 세션만 허용하고, 로그인 의료진 ID는 서버에서 결정합니다.
- 해당 임신의 유효한 APPROVED 연결과 활성 산모 계정을 확인합니다. 다른 의료진이 작성한 일정은 반환·변경하지 않습니다.
- 등록·수정·취소에는 Origin 검증과 연결 → 임신 → 일정 순서의 행 잠금을 적용합니다.
- 종료된 임신은 읽기 전용입니다. DB의 임신 상태를 저장 시 다시 검사합니다.
- 일시는 시간대가 있는 값만 수락합니다. 프론트 입력은 한국 시간이며 응답도 +09:00입니다.
- 새 등록·일시 수정은 미래만 허용합니다. 지난 일정도 미래로 재조정하거나 취소할 수 있습니다.
- 같은 UUID와 같은 원래 내용의 재요청은 같은 행을 반환합니다. 다른 내용 재사용, 수정 버전 충돌, 취소 후 수정은 409입니다.
- 취소는 상태 변경이며 삭제하지 않습니다. 지난 일정에 실제 방문 완료 상태를 자동 부여하지 않습니다.
- 수정 시 최신 값·버전·수정 시각을 보관합니다. 수정 전 값 전체를 별도 감사 테이블로 보관하는 기능은 아직 없습니다.
- 임신 종료 시 미래 일정을 자동 취소하지 않습니다. 이전 임신 상세에서는 열람할 수 있고 오늘의 활성 담당 일정에서는 제외됩니다.
- NULL 외래키의 기존 예약은 보존하되 의료진의 임신별 API에서는 노출하지 않습니다.

## 검증
- 의료진 관련 단위 테스트 58개 통과.
- 합성 계정으로 실제 API에서 CRUD, 중복 저장 방지, 수정 충돌, 접근 차단, 한국 시간, 페이지 분류, 종료 임신 읽기 전용, 기존 nullable 행 호환 검증.
- 브라우저에서 등록 → 수정 → 취소, 취소 이력, 다음 방문, 오늘 일정, 이전 임신 상태 표시 확인.
- 테스트 계정·일정은 검증 후 삭제하며 실제 계정의 일정은 생성하지 않습니다.

## 다음 별도 단계
임신 종료 요청 실제 처리, 보호자·증상 공유 범위 연결, 실제 모델 확정과 추론·기여도 연결은 이번 변경에 포함하지 않았습니다.
