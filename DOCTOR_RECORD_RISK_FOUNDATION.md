# 검진·위험도 상세 기반 (6단계)

현재 검진 입력 화면은 검진일·검진명·혈압·체중·검진 내용·검사 결과로 구성됩니다. 다음 방문 일정을 선택하면 검진과 같은 트랜잭션으로 저장하고, 재시도 시 같은 submission_key로 검진·일정 중복을 방지합니다.

위험도 화면은 검진별 추이, 선택한 검진의 확률 또는 점수, 이전 결과 대비 변화와 항목별 기여도를 표시합니다. 결과 유형과 피처 구성은 추후 모델 계약에 따라 확정합니다. 체크리스트·소견 입력 패널은 제거했습니다. 기존 검토 데이터와 API는 호환용으로 보관합니다.

실제 모델 연결 전에는 NOT_CONFIGURED 상태와 빈 예측 결과를 표시합니다.

## 관계 구조

```text
pregnancies (임신)
  └─ prenatal_records (검진 원본, 임신 1 : 검진 N)
       ├─ risk_prediction_runs (모델별 예측 입력·실행 이력, 1 : N)
       └─ risk_review_notes (의료진의 검토 메모, 1 : N)

doctors ── prenatal_records.doctor_id
doctors ── risk_review_notes.doctor_id
fetuses ── prenatal_records.fetus_id (태아별 검사일 때만 선택)
```

기존 `pregnancy_risks` 테이블과 문자열 위험도 값은 보존합니다. 새 API는 그 문자열을 확률이나 점수로 임의 변환하지 않고 `risk_prediction_runs`를 사용합니다.

## 기존 검진 테이블 변경

| 컬럼 | 타입 | 의미 |
| --- | --- | --- |
| pregnancy_id | BIGINT FK, NOT NULL | 검진 대상 임신. 기존 검진은 태아의 임신 ID로 채움 |
| fetus_id | BIGINT FK, nullable | 산모 공통 검진은 null. 쌍둥이 중 임의의 태아를 선택하지 않음 |
| pren_record_title | VARCHAR(100) | 검진명 |
| feature_schema_version | VARCHAR(40) | 당시 입력 항목·단위 정의의 버전 |
| feature_values | JSONB | 측정값. 현재는 서버의 허용 목록·숫자 형식 검증을 통과한 값만 저장 |
| submission_key | VARCHAR(36) | 저장 요청 UUID. 의료진 ID와 함께 고유 인덱스 적용 |
| payload_hash | VARCHAR(64) | 같은 요청 키로 다른 내용을 덮어쓰지 못하도록 확인 |

기존 검진 날짜·검진 내용·검사 결과·작성일·의료진 FK는 유지합니다. 현재 UI는 검진 날짜를 입력받아 한국 시간 자정으로 저장합니다. API는 한국 시간으로 날짜를 반환합니다. 같은 날의 여러 기록은 검진 번호로 구분하며, 번호 순서는 실제 측정 시간 순서를 보장하지 않습니다.

검진 원본 수정·삭제 API는 아직 제공하지 않습니다. 추후 정정은 이력 보존 방식을 먼저 정한 뒤 추가합니다.

## 예측 실행 이력

| 컬럼 | 의미 |
| --- | --- |
| prenatal_record_id | 어느 검진에서 생성한 입력인가 |
| risk_kind | MATERNAL / PRETERM |
| status | 현재는 NOT_CONFIGURED. 이후 PENDING / SUCCEEDED / FAILED 등을 연결할 자리 |
| feature_schema_version | 해당 실행의 입력 계약 버전 |
| input_snapshot (JSONB) | 모델 종류별 입력값 사본. 현재 결측은 null로 보존 |
| model_version | 실제 사용 모델 버전. 현재 null |
| output_kind / output_definition | 확률인지 위험지수인지 및 변환 정의. 현재 null |
| probability | 확률 저장 자리, 0~1, 현재 null |
| score_0_100 | 위험지수 저장 자리, 0~100, 현재 null |
| result_payload (JSONB) | 클래스별 확률 등 모델별 상세 출력 확장 자리 |
| explanation_payload (JSONB) | 기여도와 설명 방법 등 확장 자리. 현재 null |
| created_at / predicted_at | 입력 이력 생성 시각 / 실제 예측 실행 시각. 실행 전 predicted_at은 null |

검진 저장 시 모델 종류별 입력 스냅샷과 NOT_CONFIGURED 상태를 만듭니다. 이는 실제 추론 결과가 아닙니다. 외부 클라이언트가 점수·모델 버전·실행 상태를 쓰는 API는 없습니다.

모델이 확정되면 새 실행 행을 추가하고 검진 원본·이전 실행 스냅샷을 덮어쓰지 않는 방식으로 확장합니다. 서로 다른 모델 버전·출력 정의의 점수를 같은 그래프 선으로 연결하지 않습니다.

## 의료진 검토 메모

`risk_review_notes`는 검진 ID·의료진 ID·위험 종류 조합별로 메모를 저장합니다.

- `note_text`: 의료진 소견
- `checked_items`: 입력값 확인 / 추가 확인 사항 검토 / 추적 계획 기록
- `version`: 동시 편집 충돌 확인용 버전
- `updated_at`: 최근 저장 시각

현재는 최신 메모와 버전을 보관합니다. 모든 수정 문구를 남기는 별도 감사 이력 테이블은 아직 없습니다. 산모 건강과 조산 위험의 메모는 분리되며, 이 값으로 모델 결과를 수정하지 않습니다. 체크 항목은 의료진이 직접 확인하는 목록이며 자동 처방·치료 권고가 아닙니다.

## 잠정 입력 항목

서버 정의: `src/app/config/risk_features.py`, 입력 버전 `draft-v1`.

| 구분 | 저장 키 | 단위 |
| --- | --- | --- |
| 공통 | maternal_age_years | 세 |
| 공통 | systolic_bp_mmhg / diastolic_bp_mmhg | mmHg |
| 산모 건강 | temperature_c | °C |
| 산모 건강 | heart_rate_bpm | 회/분 |
| 산모 건강 | bmi_kg_m2 | kg/m² |
| 산모 건강 | hba1c_percent | % |
| 산모 건강 | fasting_glucose_mg_dl | mg/dL |
| 조산 | maternal_weight_kg | 검진 당시 kg |
| 조산 | gestational_age_at_visit_weeks | 검진 당시 주수, 출산 주수가 아님 |
| 조산 | parity | 이전 출산 횟수 |

산모 건강은 `Desktop/risk/pregnancy_risk/maternal_risk_columns.txt`의 입력 후보 8개를 참고했습니다. 원본 `age`는 저장 키 `maternal_age_years`로 통일했습니다. 모델 연결 시 버전이 명시된 변환 코드에서 다시 매핑해야 합니다.

조산은 `Desktop/risk/preterm_risk/prenatal_training_candidates.csv`의 CPP 검진 입력 후보를 참고했습니다. 소변 단백·부종 7개 부위의 원자료 코드는 의미가 확정되지 않아 UI에서 보류하고, 서버도 숫자 입력을 거부합니다. null은 허용하며 0·음성·정상으로 바꾸지 않습니다.

모든 측정값은 선택 입력입니다. 숫자 상한과 정수 검증은 형식 확인용이며 정상 범위나 위험 판정 기준이 아닙니다. `risk_level`, `preterm`, 환자 식별자, 출산 후 결과 등 허용 목록 밖 값은 입력으로 저장하지 않습니다.

입력 정의·단위를 바꾸면 새 버전을 만들고 기존 버전 정의를 보존해야 합니다. 학습 단계의 결측 대체·스케일링·특징 생성은 아직 실행하지 않습니다.

## 화면

- 검진 입력: 공통 측정값 / 산모 건강 후보 / 조산 후보 / 보류 항목 / 검진 메모
- 기록 조회: 실제 원본과 원래의 결측값 조회
- 위험도 상세: 그래프 영역 → 검진 날짜 선택 → 선택 시점 결과 / 입력값·직전 검진 대비 변화 / 의료진 소견
- 기간 선택과 시연 점수 제거
- 실제 예측이 없으면 그래프에 0점 선을 그리지 않고 결과 없음 표시
- 체중 주당 변화 = (이번 체중 - 이전 체중) / 검진 간격 일수 × 7. 간격이 0이거나 값이 없으면 계산하지 않음
- 변화량은 관측값 비교일 뿐 위험 기여도나 인과 원인이 아님

## API·권한

의료진 세션 쿠키 경로인 `/doctors/auth/workspace` 아래에서 제공합니다.

- GET `/feature-schema`
- GET `/pregnancies/{id}/records`
- POST `/pregnancies/{id}/records`
- PUT `/pregnancies/{id}/records/{record_id}/reviews/{MATERNAL|PRETERM}`

자격 승인이 완료되고 해당 임신의 연결을 수락한 의료진만 접근합니다. 현재는 본인이 작성한 검진만 조회합니다. 연결 해제·비활성 산모는 접근을 거부하고, 종료된 임신은 읽기 전용입니다. 검토 메모는 요청 버전이 현재 버전과 다르면 409로 거부합니다.

방문 일정 등록·수정과 증상 일지·보호자 연락처 연결은 후속 단계입니다.

## 적용·검증

과거 DB 이관 파일은 정리 전 Git 이력에 보관되어 있습니다. 새 DB의 테이블은 서버 시작 시 ORM으로 생성됩니다. 기존 DB의 컬럼·제약 변경과 데이터 변환은 자동 적용되지 않으므로 해당 도입 시점의 이관 내용을 확인해야 합니다.

기존 검진의 임신을 복원할 수 없는 행이 있으면 NOT NULL 적용 단계에서 전체 트랜잭션을 중단합니다. 임의로 삭제하거나 다른 임신에 연결하지 않습니다. 마이그레이션은 재실행할 수 있습니다.

`PYTHONPATH=src python -m unittest discover -s tests -p 'test_doctor*.py' -q`

입력 형식·정답 컬럼 차단·null/0 구분·코드 보류·미래 날짜·권한·종료 임신 제한을 검사합니다. 별도 합성 데이터로 실제 DB 저장, 중복 요청 방지, 한국 날짜, 실행 전 null 결과, 검토 메모와 버전 충돌, 브라우저 새로고침 후 유지·날짜/위험 종류별 소견 분리를 확인합니다. 검증 후 합성 계정과 기록을 정리합니다.
