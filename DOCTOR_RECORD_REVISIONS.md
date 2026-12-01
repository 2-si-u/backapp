# 검진 기록 정정·수정 이력 · 10단계

## 화면과 흐름
1. 의료진 `기록 조회`에서 현재 버전(v1, v2…)을 확인하고 `기록 정정`을 선택합니다.
2. 검진일·검진명·측정값·검진 메모·검사 결과를 수정하고 정정 사유를 필수 입력합니다.
3. 저장하면 같은 검진 ID에 새 버전을 추가합니다. 별도의 새 방문은 새 검진으로 등록합니다.
4. `정정 이력`에서 버전을 선택하여 당시의 저장 내용, 직전 버전과의 차이, 사유·보관 시각, 당시 예측 입력과 소견을 조회합니다.

정정은 본인이 작성한 검진만 가능하며 산모·임신·태아·작성자 연결을 바꾸지 않습니다. 종료된 임신은 기존 정책대로 이력 조회만 허용합니다. 새로운 모델 학습·추론은 실행하지 않습니다.

## 보존 원칙
- `prenatal_records`에는 최신 값이 있고, `prenatal_record_revisions`에 각 버전 전체 스냅샷을 추가합니다. API에는 과거 버전의 수정·삭제 기능이 없습니다.
- 새 검진은 v1 스냅샷을 함께 만듭니다. 정정 시 v2, v3…와 정정 사유·작성 의료진 ID·시각을 추가합니다.
- 변경 없는 요청은 거절하고 저장 UUID 재요청은 중복 버전을 만들지 않습니다.
- 기존 예측 실행 행을 수정·삭제하지 않습니다. 예측·검토 메모를 검진 버전에 귀속시켜 새 값에 옛 결과를 붙이지 않습니다.
- 정정 버전에는 별도 NOT_CONFIGURED 입력 스냅샷과 빈 검토 칸을 만듭니다. 과거 소견을 자동 복사하지 않습니다.
- 정정 전 브라우저에서 소견을 저장하려 하면 검진 버전 충돌로 409입니다. 검토 메모 자체의 동시 수정 버전도 별도로 검사합니다.
- 태아 연결, 기존 EHG, 병원 확인 예정일, 원래 생성 시각은 정정 화면에서 바꾸지 않고 스냅샷에도 보관합니다.
- 검진일을 바꾸지 않으면 기존 시각을 보존합니다. 검진일 변경은 기존 날짜 입력 방식대로 한국 시간 자정으로 저장합니다.
- null·0·항목 없음은 구분하여 보관하고 차이에도 구분 표시합니다. 날짜의 UTC/+09:00 표기나 소수초 자리 차이는 실제 시각이 같으면 변경으로 표시하지 않습니다.

## DB / ERD 변경

| 테이블 | 변경 |
| --- | --- |
| prenatal_records | record_version INTEGER NOT NULL DEFAULT 1, record_updated_at TIMESTAMPTZ nullable |
| risk_prediction_runs | record_version INTEGER NOT NULL DEFAULT 1 추가 |
| risk_review_notes | record_version INTEGER NOT NULL DEFAULT 1 추가. 기존 고유 제약을 (prenatal_record_id, doctor_id, risk_kind, record_version)으로 변경 |
| prenatal_record_revisions | 새 테이블: id, prenatal_record_id FK, record_version, doctor_id FK, snapshot JSONB, reason TEXT, created_at TIMESTAMPTZ, submission_key VARCHAR(36) nullable, payload_hash VARCHAR(64) nullable |

새 이력 테이블은 `(prenatal_record_id, record_version)`과 `(doctor_id, submission_key)`를 각각 고유하게 제한합니다. 기존 검진 생성 요청의 submission_key·payload_hash는 정정 시 변경하지 않습니다.

로컬 DB 적용 완료. 다른 환경의 기존 DB 변경 시 다음 사항을 확인합니다.
과거 DB 이관 파일은 정리 전 Git 이력에 보관되어 있습니다. 새 DB의 테이블은 서버 시작 시 ORM으로 생성됩니다. 기존 DB의 컬럼·제약 변경과 데이터 변환은 자동 적용되지 않으므로 해당 도입 시점의 이관 내용을 확인해야 합니다.

기존 행은 현재 값을 v1으로 보관하고 이유를 **'이력 관리 시작 시점의 기록'**으로 남깁니다. 도입 전에 DB에서 변경했던 과거까지 복원한 것은 아닙니다. 기존 예측·검토 메모는 v1에 귀속합니다. 재실행해도 보관된 스냅샷·이미 정정된 버전·예측·소견을 덮어쓰지 않습니다.

## API

공통 접두사 `/doctors/auth/workspace/pregnancies/{pregnancyId}`:

- GET `/records`: 현재 버전의 값·예측·검토 메모. 최근 검진 100건.
- GET `/records/{recordId}`: 본인 검진 1건의 최신 버전. 정정 화면은 목록의 100건 제한과 무관하게 조회합니다.
- POST `/records/{recordId}/corrections`: submission_key, expected_record_version, correction_reason, visit_date, title, notes, test_results, feature_schema_version, features.
- GET `/records/{recordId}/history?page=1&page_size=10`: 원본·정정 스냅샷, 전후 차이, 해당 버전의 예측 실행과 검토 메모. 최대 20건씩 조회.
- PUT `/records/{recordId}/reviews/{kind}`: 기존 expected_version 외에 expected_record_version을 함께 전달합니다. 옛 클라이언트는 기본 v1로 처리되어 v2 이상에 잘못 저장되지 않습니다.

승인 의료진 세션·활성 산모·유효한 임신별 연결·기록 작성자 일치를 검사합니다. 정정과 소견 저장은 연결 → 임신 → 검진 순서로 잠그고 예상 버전이 다르면 409입니다. 이력 조회는 검진에 공유 잠금을 걸어 조회 도중 새 정정 버전이 섞이지 않게 합니다. 쓰기 Origin 검사와 no-store 응답을 유지합니다.

## 범위와 한계
- 현재 입력 계약 draft-v1을 사용하는 기록을 정정합니다. 다른 입력 항목 버전의 정정 변환은 아직 제공하지 않습니다.
- 정정 이력은 추가만 가능하지만 DB 관리자 직접 수정까지 방지하는 변조 방지 감사 시스템을 구현한 것은 아닙니다.
- 검토 소견은 현재 버전 안에서 최신 값으로 수정합니다. 정정 후에는 이전 검진 버전의 소견을 변경하지 않습니다. 같은 버전 안의 소견 수정 전 문장까지 모두 보관하는 별도 이력은 없습니다.
- 확정된 임신 종료 자체를 취소하거나 과거 버전으로 자동 복원하는 기능은 없습니다.
- 일반 사용자 프론트와 커뮤니티는 변경하지 않았습니다. 실제 모델 연결은 보류합니다.

## 검증
- 의료진 단위 테스트 86개 통과. 사유·피처·미래 날짜 검증, 연결/작성자 변경 차단, deep copy, null·0·누락 차이, 시각 표기 동등성, 오래된 소견 저장 차단.
- 합성 데이터의 실제 API에서 정정·중복 방지·버전 충돌·Origin/권한·변경 없음 차단·과거 예측/원본/소견 보존·현재 목록 분리·이력 페이지 이동·기존 기록 마이그레이션·기존 시각/태아/EHG 보존·재실행·종료 임신 읽기 전용 확인.
- 브라우저에서 v2 → v3 정정, 전후 차이, v1 원본·소견 조회, 새 버전 소견 저장과 과거 결과 미재사용 확인.
- 브라우저 보존 검증의 33점은 합성 계정에만 저장한 테스트 값이며 실제 모델 실행 결과가 아닙니다. 해당 계정과 모든 기록·예측·이력은 검증 후 삭제합니다.

## 남은 단계
11단계: 다른 산모 검색·접근 권한. 이 단계 후 요청한 개발 범위를 마무리합니다.
