# 의료진 산모 조회·검진 기록 열람

## 현재 동작

- 자격 승인이 완료된 활성 의료진은 모든 활성 산모 계정에 등록된 임신과 검진 기록을 조회합니다.
- 담당 연결, 산모의 개별 열람 승인, 승인 기한은 기록 조회 조건에 포함하지 않습니다.
- 산모 조회는 등록 최신순 10건씩 표시하며 이름 전체·임신 ID 정확 검색과 임신 중·종료 상태 필터를 제공합니다. 이름, 주수, 예정일, 태명, 최근 검진일과 기록 수를 미리 봅니다.
- GET /directory/{pregnancyId}/overview는 상세 개요, 최근 검진, 본인 담당 임신의 다음 방문 일정을 제공합니다.
- 대시보드 GET /recent-records는 본인이 작성한 현재 담당 산모의 최근 검진 5건을 반환합니다.
- 각 임신의 검진 기록 보기에서 모든 작성 의료진의 검진값, 검사 결과, 예측 결과, 소견과 버전별 정정 이력을 읽습니다.
- 기록과 이력 조회는 임신 ID와 기록 소속을 검사하며 탈퇴·비활성 산모 계정은 제외합니다.
- 담당 관리와 검진 작성·수정은 기존 담당 연결과 원 작성자 권한을 사용합니다.
- 모델이 연결되지 않은 기록은 NOT_CONFIGURED 상태이며 예측값이 없습니다.

## API

의료진 접두사는 /doctors/auth/workspace 입니다. 모든 경로에서 approved_doctor로 세션과 자격 승인을 검사하고 Cache-Control: no-store를 사용합니다.

- GET /directory?query=&pregnancy_status=active&page=1&page_size=10
- GET /directory/{pregnancyId}/records
- GET /directory/{pregnancyId}/records/{recordId}
- GET /directory/{pregnancyId}/records/{recordId}/history

응답의 access는 기존 형태와 호환을 위해 null로 남깁니다. 현재 의료진 UI는 승인 상태나 열람 기한을 사용하지 않습니다.

## 과거 열람 승인 기능

clinical_record_access와 clinical_record_access_events 및 기존 요청·결정 API는 기존 호출과 저장된 이력의 호환을 위해 남아 있습니다. 현재 검진 조회는 이 승인 행을 생성하거나 참조하지 않으며, 과거 승인 철회·만료도 의료진의 현재 조회 권한을 변경하지 않습니다. 현재 직접 조회는 승인 행에 연결되는 과거 이벤트 로그에 기록하지 않습니다.

이번 변경은 새 테이블이나 기존 데이터 이관을 요구하지 않습니다.
