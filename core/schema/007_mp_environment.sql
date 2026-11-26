-- 007_mp_environment.sql — separa transações e cobranças de teste das de produção

BEGIN;

ALTER TABLE mp_transactions
  ADD COLUMN environment TEXT NOT NULL DEFAULT 'production'
  CHECK (environment IN ('production', 'test', 'demo'));

UPDATE mp_transactions SET environment = 'demo' WHERE source = 'demo';

ALTER TABLE payment_charges
  ADD COLUMN environment TEXT NOT NULL DEFAULT 'production'
  CHECK (environment IN ('production', 'test'));

INSERT INTO schema_migrations (version, applied_at)
VALUES (7, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
