ALTER TABLE prenatal_records
    ADD COLUMN IF NOT EXISTS record_version INTEGER NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS record_updated_at TIMESTAMPTZ;
-- statement
ALTER TABLE risk_prediction_runs ADD COLUMN IF NOT EXISTS record_version INTEGER NOT NULL DEFAULT 1;
-- statement
ALTER TABLE risk_review_notes ADD COLUMN IF NOT EXISTS record_version INTEGER NOT NULL DEFAULT 1;
-- statement
ALTER TABLE risk_review_notes DROP CONSTRAINT IF EXISTS uq_risk_review_owner;
-- statement
DROP INDEX IF EXISTS uq_risk_review_owner;
-- statement
CREATE UNIQUE INDEX IF NOT EXISTS uq_risk_review_owner ON risk_review_notes (prenatal_record_id, doctor_id, risk_kind, record_version);
-- statement
INSERT INTO prenatal_record_revisions (prenatal_record_id, record_version, doctor_id, snapshot, reason, created_at)
SELECT id, 1, doctor_id,
    jsonb_build_object('title', pren_record_title,
      'visited_at', to_char(timezone('Asia/Seoul', pren_record_visited_at), 'YYYY-MM-DD"T"HH24:MI:SS.US') || '+09:00',
      'notes', pren_record_examination_notes, 'test_results', pren_record_test_results,
      'feature_schema_version', feature_schema_version, 'feature_values', feature_values,
      'fetus_id', fetus_id, 'confirmed_due_date', pren_record_confirmed_due_date, 'ehg', pren_record_ehg,
      'original_created_at', pren_record_created_at), '이력 관리 시작 시점의 기록', now()
FROM prenatal_records WHERE record_version = 1
ON CONFLICT (prenatal_record_id, record_version) DO NOTHING;
