ALTER TABLE pregnancy_end_requests ADD COLUMN IF NOT EXISTS closure_id BIGINT REFERENCES pregnancy_closures(id);
-- statement
CREATE INDEX IF NOT EXISTS ix_end_request_closure ON pregnancy_end_requests (closure_id);
-- statement
CREATE UNIQUE INDEX IF NOT EXISTS uq_end_request_closure_fetus ON pregnancy_end_requests (closure_id, fetus_id);
-- statement
CREATE UNIQUE INDEX IF NOT EXISTS uq_closure_pending_pregnancy ON pregnancy_closures (pregnancy_id) WHERE status = 'CONSIDERING';
