-- 013_customer_payment_methods.sql — formas de pagamento por cliente

BEGIN;

CREATE TABLE customer_payment_methods (
  id                  TEXT PRIMARY KEY,
  customer_id         TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
  method              TEXT NOT NULL CHECK (method IN ('pix_static', 'cash', 'card', 'stripe')),
  provider            TEXT NOT NULL DEFAULT '',
  payer_key           TEXT NOT NULL DEFAULT '',
  payer_name          TEXT,
  payer_document      TEXT,
  payer_document_type TEXT,
  payer_email         TEXT,
  payer_phone         TEXT,
  payer_id            TEXT,
  first_seen_at       INTEGER NOT NULL,
  last_seen_at        INTEGER NOT NULL,
  times_used          INTEGER NOT NULL DEFAULT 1 CHECK (times_used >= 1),
  metadata_json       TEXT,
  UNIQUE (customer_id, method, provider, payer_key)
) STRICT;

CREATE INDEX idx_customer_payment_methods_customer
  ON customer_payment_methods(customer_id, last_seen_at);

CREATE INDEX idx_customer_payment_methods_payer
  ON customer_payment_methods(payer_key, last_seen_at);

-- Aprendizado retroativo: Pix já vinculados a pedidos entram no perfil.
INSERT OR IGNORE INTO customer_payment_methods
  (id, customer_id, method, provider, payer_key, payer_name, payer_document,
   payer_document_type, payer_email, payer_phone, payer_id,
   first_seen_at, last_seen_at, times_used)
SELECT t.id || ':pm', o.customer_id, 'pix_static', 'mercadopago', '',
       t.payer_name, t.payer_document, t.payer_document_type, t.payer_email,
       t.payer_phone, t.payer_id,
       COALESCE(t.date_created, t.synced_at), t.synced_at, 1
FROM mp_transactions t JOIN orders o ON o.id = t.order_id
WHERE t.order_id IS NOT NULL;

INSERT OR IGNORE INTO customer_payment_methods
  (id, customer_id, method, provider, payer_key, payer_name, payer_document,
   payer_document_type, payer_email, payer_phone, payer_id,
   first_seen_at, last_seen_at, times_used)
SELECT t.id || ':id', o.customer_id, 'pix_static', 'mercadopago',
       'id:' || t.payer_id, t.payer_name, t.payer_document,
       t.payer_document_type, t.payer_email, t.payer_phone, t.payer_id,
       COALESCE(t.date_created, t.synced_at), t.synced_at, 1
FROM mp_transactions t JOIN orders o ON o.id = t.order_id
WHERE t.order_id IS NOT NULL AND t.payer_id IS NOT NULL AND t.payer_id <> '';

INSERT OR IGNORE INTO customer_payment_methods
  (id, customer_id, method, provider, payer_key, payer_name, payer_document,
   payer_document_type, payer_email, payer_phone, payer_id,
   first_seen_at, last_seen_at, times_used)
SELECT t.id || ':doc', o.customer_id, 'pix_static', 'mercadopago',
       'doc:' || t.payer_document, t.payer_name, t.payer_document,
       t.payer_document_type, t.payer_email, t.payer_phone, t.payer_id,
       COALESCE(t.date_created, t.synced_at), t.synced_at, 1
FROM mp_transactions t JOIN orders o ON o.id = t.order_id
WHERE t.order_id IS NOT NULL AND t.payer_document IS NOT NULL AND t.payer_document <> '';

INSERT OR IGNORE INTO customer_payment_methods
  (id, customer_id, method, provider, payer_key, payer_name, payer_document,
   payer_document_type, payer_email, payer_phone, payer_id,
   first_seen_at, last_seen_at, times_used)
SELECT t.id || ':email', o.customer_id, 'pix_static', 'mercadopago',
       'email:' || lower(t.payer_email), t.payer_name, t.payer_document,
       t.payer_document_type, t.payer_email, t.payer_phone, t.payer_id,
       COALESCE(t.date_created, t.synced_at), t.synced_at, 1
FROM mp_transactions t JOIN orders o ON o.id = t.order_id
WHERE t.order_id IS NOT NULL AND t.payer_email IS NOT NULL AND t.payer_email <> '';

INSERT OR IGNORE INTO customer_payment_methods
  (id, customer_id, method, provider, payer_key, payer_name, payer_document,
   payer_document_type, payer_email, payer_phone, payer_id,
   first_seen_at, last_seen_at, times_used)
SELECT t.id || ':phone', o.customer_id, 'pix_static', 'mercadopago',
       'phone:' || t.payer_phone, t.payer_name, t.payer_document,
       t.payer_document_type, t.payer_email, t.payer_phone, t.payer_id,
       COALESCE(t.date_created, t.synced_at), t.synced_at, 1
FROM mp_transactions t JOIN orders o ON o.id = t.order_id
WHERE t.order_id IS NOT NULL AND t.payer_phone IS NOT NULL AND t.payer_phone <> '';

INSERT INTO schema_migrations (version, applied_at)
VALUES (13, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
