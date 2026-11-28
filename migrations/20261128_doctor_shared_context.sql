ALTER TABLE pregnancy_care_links
    ADD COLUMN IF NOT EXISTS share_symptoms BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS share_guardian_contacts BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS sharing_version INTEGER NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS sharing_updated_at TIMESTAMPTZ;
-- statement
ALTER TABLE relationship
    ADD COLUMN IF NOT EXISTS share_contact_with_doctors BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS contact_sharing_version INTEGER NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS contact_sharing_updated_at TIMESTAMPTZ;
-- statement
CREATE INDEX IF NOT EXISTS ix_pregnancy_records_pregnancy_date ON pregnancy_records (pregnancy_id, preg_record_date, id);
