-- 008_payer.sql — dados do pagador disponíveis na API do Mercado Pago

BEGIN;

ALTER TABLE mp_transactions ADD COLUMN payer_name TEXT;
ALTER TABLE mp_transactions ADD COLUMN payer_document TEXT;
ALTER TABLE mp_transactions ADD COLUMN payer_document_type TEXT;
ALTER TABLE mp_transactions ADD COLUMN payer_phone TEXT;
ALTER TABLE mp_transactions ADD COLUMN payer_id TEXT;
ALTER TABLE mp_transactions ADD COLUMN payer_bank TEXT;

INSERT INTO schema_migrations (version, applied_at)
VALUES (8, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
