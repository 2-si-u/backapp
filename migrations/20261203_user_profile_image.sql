-- 기존 회원의 프로필 사진은 NULL로 시작합니다.
ALTER TABLE users ADD COLUMN IF NOT EXISTS user_profile_image_key VARCHAR(255);
