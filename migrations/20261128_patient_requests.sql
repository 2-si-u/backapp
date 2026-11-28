ALTER TABLE pregnancy_care_links ALTER COLUMN preg_care_link_code DROP NOT NULL;
-- statement
ALTER TABLE pregnancy_care_links ALTER COLUMN preg_care_link_code_expires_at DROP NOT NULL;
-- statement
ALTER TABLE pregnancy_care_links ALTER COLUMN preg_care_link_approved_at DROP NOT NULL;
-- statement
ALTER TABLE pregnancy_care_links ADD COLUMN IF NOT EXISTS preg_care_link_requested_at TIMESTAMPTZ;
-- statement
ALTER TABLE pregnancy_care_links ADD COLUMN IF NOT EXISTS preg_care_link_request_status VARCHAR(16);
-- statement
UPDATE pregnancy_care_links SET preg_care_link_requested_at = COALESCE(preg_care_link_approved_at, NOW()) WHERE preg_care_link_requested_at IS NULL;
-- statement
UPDATE pregnancy_care_links SET preg_care_link_request_status = CASE WHEN preg_care_link_status AND preg_care_link_revoked_at IS NULL THEN 'APPROVED' ELSE 'REVOKED' END WHERE preg_care_link_request_status IS NULL;
-- statement
ALTER TABLE pregnancy_care_links ALTER COLUMN preg_care_link_requested_at SET NOT NULL;
-- statement
ALTER TABLE pregnancy_care_links ALTER COLUMN preg_care_link_request_status SET NOT NULL;
-- statement
CREATE INDEX IF NOT EXISTS ix_care_links_doctor_request_status ON pregnancy_care_links (doctor_id, preg_care_link_request_status);
