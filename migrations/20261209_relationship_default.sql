-- 보호자가 고른 기본 산모. 기존 연결은 모두 FALSE로 시작합니다.
-- create_all은 기존 테이블에 컬럼을 추가하지 않으므로, 서버를 새 코드로 켜기 전에 직접 적용해야 합니다.
ALTER TABLE relationship ADD COLUMN IF NOT EXISTS relationship_is_default BOOLEAN NOT NULL DEFAULT FALSE;

CREATE UNIQUE INDEX IF NOT EXISTS uq_relationship_default_per_user
    ON relationship (user_id) WHERE relationship_is_default;
