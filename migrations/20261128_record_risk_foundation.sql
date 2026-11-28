ALTER TABLE prenatal_records ADD COLUMN IF NOT EXISTS pregnancy_id BIGINT;
-- statement
UPDATE prenatal_records AS record SET pregnancy_id = fetus.pregnancy_id FROM fetuses AS fetus WHERE record.fetus_id = fetus.id AND record.pregnancy_id IS NULL;
-- statement
ALTER TABLE prenatal_records ALTER COLUMN pregnancy_id SET NOT NULL;
-- statement
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_prenatal_pregnancy' AND conrelid = 'prenatal_records'::regclass) THEN ALTER TABLE prenatal_records ADD CONSTRAINT fk_prenatal_pregnancy FOREIGN KEY (pregnancy_id) REFERENCES pregnancies(id); END IF; END $$;
-- statement
ALTER TABLE prenatal_records ALTER COLUMN fetus_id DROP NOT NULL;
-- statement
ALTER TABLE prenatal_records ADD COLUMN IF NOT EXISTS pren_record_title VARCHAR(100) NOT NULL DEFAULT '산전 검진';
-- statement
ALTER TABLE prenatal_records ADD COLUMN IF NOT EXISTS feature_schema_version VARCHAR(40) NOT NULL DEFAULT 'draft-v1';
-- statement
ALTER TABLE prenatal_records ADD COLUMN IF NOT EXISTS feature_values JSONB NOT NULL DEFAULT '{}';
-- statement
ALTER TABLE prenatal_records ADD COLUMN IF NOT EXISTS submission_key VARCHAR(36);
-- statement
ALTER TABLE prenatal_records ADD COLUMN IF NOT EXISTS payload_hash VARCHAR(64);
-- statement
CREATE UNIQUE INDEX IF NOT EXISTS uq_prenatal_submission ON prenatal_records (doctor_id, submission_key);
-- statement
CREATE INDEX IF NOT EXISTS ix_prenatal_pregnancy_doctor_visit ON prenatal_records (pregnancy_id, doctor_id, pren_record_visited_at);
