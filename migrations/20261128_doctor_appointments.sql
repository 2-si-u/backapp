ALTER TABLE reservations
    ADD COLUMN IF NOT EXISTS reservation_status VARCHAR(16) NOT NULL DEFAULT 'SCHEDULED',
    ADD COLUMN IF NOT EXISTS reservation_memo TEXT NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS reservation_version INTEGER NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS reservation_created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS reservation_updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS reservation_cancelled_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS submission_key VARCHAR(36),
    ADD COLUMN IF NOT EXISTS payload_hash VARCHAR(64);
-- statement
CREATE UNIQUE INDEX IF NOT EXISTS uq_reservation_submission ON reservations (doctor_id, submission_key);
-- statement
CREATE INDEX IF NOT EXISTS ix_reservation_doctor_pregnancy_date ON reservations (doctor_id, pregnancy_id, reservations_date);
