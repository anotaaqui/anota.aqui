-- 006_pix_modal.sql — aviso bloqueante ao receber Pix

BEGIN;

ALTER TABLE payment_settings
  ADD COLUMN pix_modal INTEGER NOT NULL DEFAULT 1
  CHECK (pix_modal IN (0, 1));

INSERT INTO schema_migrations (version, applied_at)
VALUES (6, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
