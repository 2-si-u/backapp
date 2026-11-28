# 의료진 공유 정보 연결 · 9단계

## 연결한 화면
- 의료진 산모 상세 개요: 산모 연락처 + 동의된 보호자 연락처 + 공유된 산모 증상 목록.
- 증상: 한국 시간 날짜, 산모가 선택한 컨디션, 증상 종류, 메모. 최신순 5건씩 이동, 메모 펼쳐보기.
- 일반 프론트 마이페이지 → 의료진 정보 공유 설정(`/pregnancies/sharing`).
- 산모는 각 임신·의료진별로 증상 공유 및 보호자 연락처 공유를 선택하여 저장합니다.
- 보호자는 자신이 승인 연결된 임신별로 본인 이름·회원 연락처 공개를 선택하여 저장합니다.

증상 작성 화면과 보호자 연결 생성·승인 화면 자체는 이번 단계에 구현하지 않았습니다. 기존 `pregnancy_records`, `pregnancy_symptoms`, 승인된 `relationship`에 저장된 정보를 읽는 연결이며, 해당 데이터가 없으면 실제 빈 상태로 표시합니다. 임의 데이터나 설문 기반 진단은 생성하지 않습니다.

## 공유 기준
1. 실제 승인 세션 + 유효한 해당 임신의 의료진 연결 + 활성 산모 계정이 필요합니다.
2. 증상은 산모가 그 임신의 해당 의료진에게 공유를 켠 경우에만 조회합니다. 공유 범위는 해당 임신의 과거·이후 기록이며 화면에도 안내합니다.
3. 보호자 연락처는 위 산모 설정과 보호자 본인의 공개 동의가 모두 필요합니다.
4. 보호자 연결은 승인 상태=true, 승인 시각 존재, 해제 시각 없음이어야 하며, 보호자 회원도 활성·미삭제 상태여야 합니다.
5. 산모 본인의 보호자 관계 행은 보호자로 중복 표시하지 않습니다. 같은 보호자의 중복 연결도 한 번만 표시합니다.
6. 보호자의 `relationship_access_scope`는 보호자가 기록을 읽을 범위입니다. 이를 의료진에게 연락처를 공개하는 동의로 해석하거나 변경하지 않습니다.
7. 관계 구분(배우자·부모 등) 컬럼이 없어 이름과 '보호자'만 표시합니다. 대표 보호자를 임의 지정하지 않습니다.

공유 기본값은 false입니다. 기존 연결·증상에 자동 동의를 부여하지 않습니다. 미공유 증상은 목록뿐 아니라 전체 건수도 null로 반환합니다. 공유 조회는 no-store이며 이후 조회마다 설정을 검사합니다. 이미 열린 브라우저 화면을 원격으로 지우는 실시간 기능은 없고 공유 철회 후 다음 조회부터 내용이 제외됩니다.

## DB / ERD 변경

기존 `pregnancy_care_links` 추가:

| 컬럼 | 타입 / 의미 |
| --- | --- |
| share_symptoms | BOOLEAN NOT NULL DEFAULT false, 의료진별 증상 공유 |
| share_guardian_contacts | BOOLEAN NOT NULL DEFAULT false, 의료진별 보호자 연락처 공유 허용 |
| sharing_version | INTEGER NOT NULL DEFAULT 1, 동시 수정 충돌 검사 |
| sharing_updated_at | TIMESTAMPTZ nullable, 설정 변경 시각 |

기존 `relationship` 추가:

| 컬럼 | 타입 / 의미 |
| --- | --- |
| share_contact_with_doctors | BOOLEAN NOT NULL DEFAULT false, 보호자 본인의 연락처 공개 동의 |
| contact_sharing_version | INTEGER NOT NULL DEFAULT 1 |
| contact_sharing_updated_at | TIMESTAMPTZ nullable |

새 테이블이나 기존 FK 변경은 없습니다. `pregnancy_records(pregnancy_id, preg_record_date, id)` 조회 인덱스 추가.

로컬 DB 적용 완료. 다른 환경에서는 코드 실행 전 해당 브랜치에서:
```powershell
python scripts/migrate_doctor_shared_context.py
```
재실행해도 기존 동의·기록을 덮어쓰지 않습니다. 설정 변경은 최신 버전 확인 후 행 잠금 안에서 처리하며 충돌은 409입니다. 중복 승인 관계가 있으면 해당 임신의 본인 관계들을 함께 갱신하여 철회 누락을 방지합니다. 변경된 설정의 최신 값·버전·시각을 저장하며 별도 동의 전문/변경 이력 테이블은 이번 범위에 없습니다.

## API

의료진:
- GET `/doctors/auth/workspace/pregnancies/{id}/shared-context?page=1&page_size=5`
- page>=1, page_size=1..20. 보호자 연락처와 증상 목록은 별도 shared 플래그를 반환합니다.
- 다른 의료진 ID를 입력받지 않고 로그인 의료진으로 제한합니다. 이전 임신에서도 현재 공유 설정을 확인한 후 읽기만 허용합니다.
- 설문 응답 원문(`preg_record_survey_answers`), 임의로 해석한 설문 값, 모델 입력값은 반환하지 않습니다.
- 미래 시각의 증상 기록과 다른 임신의 기록은 제외합니다. 정의되지 않은 컨디션·증상 코드는 화면에서 '분류 미확인'으로 표시합니다.

일반 사용자:
- GET `/pregnancies/sharing-settings`: 본인이 소유한 임신의 승인 의료진 설정 + 본인의 승인된 보호자 연결 설정.
- PUT `/pregnancies/{id}/doctor-sharing/{doctorId}`: share_symptoms, share_guardian_contacts, expected_version. 산모 본인만 변경 가능.
- PUT `/pregnancies/{id}/guardian-contact-sharing`: share_contact, expected_version. 연결된 보호자 본인만 변경 가능.
- 두 PUT API 모두 Origin·활성 로그인·DB 관계를 확인합니다. 클라이언트가 사용자 ID를 지정할 수 없습니다.
- 임신 종료 후에도 본인의 공유 설정은 변경·철회할 수 있습니다. 임상 기록의 읽기 전용 규칙과 분리합니다.

## 검증
- 의료진 단위 테스트 78개 통과.
- 합성 데이터의 실제 API에서 기본 비공유, 양쪽 동의, 즉시 철회, 임신별 격리, 다른 사용자 변경 차단, Origin·버전 충돌, 중복 관계 처리, 미승인·해제·비활성·본인 중복 제외, 미래·설문 원문 제외, 페이지 이동, 이전 임신 설정 검증.
- 브라우저에서 증상 페이지 이동·메모 펼치기, 보호자 철회 후 연락처 제외, 산모 철회 후 연락처·증상 제외 확인.
- 합성 계정·증상·관계는 검증 후 삭제합니다. 실제 계정의 공유 설정은 변경하지 않습니다.

## 남은 범위
10단계 검진 기록 정정·수정 이력 → 11단계 다른 산모 검색·접근 권한. 실제 모델 연결은 보류합니다.
