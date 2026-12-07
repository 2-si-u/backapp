-- Order 모델에 추가된 결제 컬럼. create_all 은 기존 테이블에 컬럼을 추가하지 않습니다.
ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment_method VARCHAR(30);
ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment_status VARCHAR(30) NOT NULL DEFAULT 'PENDING';
