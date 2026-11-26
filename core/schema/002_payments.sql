-- 002_payments.sql — Mercado Pago e política de confirmação
-- Regra dura: em mercadopago, a declaração do administrador é sempre 0.

BEGIN;

-- order_events precisa aceitar o ator 'provider' (confirmação automática).
ALTER TABLE order_events RENAME TO order_events_legacy;

CREATE TABLE order_events (
  id          TEXT PRIMARY KEY,
  order_id    TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  from_status TEXT,
  to_status   TEXT NOT NULL,
  actor       TEXT NOT NULL CHECK (actor IN ('human', 'agent', 'system', 'provider')),
  actor_ref   TEXT,
  run_id      TEXT,
  ts          INTEGER NOT NULL,
  meta_json   TEXT
) STRICT;

INSERT INTO order_events (id, order_id, from_status, to_status, actor, actor_ref, run_id, ts, meta_json)
SELECT id, order_id, from_status, to_status, actor, actor_ref, run_id, ts, meta_json
FROM order_events_legacy;

DROP TABLE order_events_legacy;

CREATE INDEX idx_order_events_order ON order_events(order_id, ts);

CREATE TABLE payment_settings (
  id                      INTEGER PRIMARY KEY CHECK (id = 1),
  mode                    TEXT NOT NULL DEFAULT 'manual'
                            CHECK (mode IN ('manual', 'mercadopago')),
  allow_admin_declaration INTEGER NOT NULL DEFAULT 1
                            CHECK (allow_admin_declaration IN (0, 1)),
  admin_ids_json          TEXT NOT NULL DEFAULT '["admin"]',
  mp_access_token_ciphertext TEXT,
  mp_token_hint           TEXT,
  mp_sandbox              INTEGER NOT NULL DEFAULT 0 CHECK (mp_sandbox IN (0, 1)),
  updated_at              INTEGER NOT NULL,
  CHECK (mode <> 'mercadopago' OR allow_admin_declaration = 0)
) STRICT;

INSERT INTO payment_settings (id, mode, allow_admin_declaration, admin_ids_json, updated_at)
VALUES (1, 'manual', 1, '["admin"]', CAST(strftime('%s', 'now') AS INTEGER) * 1000);

CREATE TABLE payment_charges (
  id                 TEXT PRIMARY KEY,
  order_id           TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  provider           TEXT NOT NULL CHECK (provider IN ('mercadopago')),
  provider_payment_id TEXT,
  external_reference TEXT NOT NULL UNIQUE,
  amount_cents       INTEGER NOT NULL CHECK (amount_cents > 0),
  status             TEXT NOT NULL DEFAULT 'pending'
                       CHECK (status IN ('pending', 'approved', 'rejected', 'expired', 'canceled', 'refunded')),
  copy_paste         TEXT,
  qr_image           TEXT,
  expires_at         INTEGER,
  last_checked_at    INTEGER,
  attempts           INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  fee_cents          INTEGER,
  net_amount_cents   INTEGER,
  created_at         INTEGER NOT NULL,
  updated_at         INTEGER NOT NULL
) STRICT;

-- Uma única cobrança pendente por pedido.
CREATE UNIQUE INDEX uq_payment_charge_pending
  ON payment_charges(order_id)
  WHERE status = 'pending';

CREATE INDEX idx_payment_charges_status ON payment_charges(status, created_at);

CREATE TABLE payment_events (
  id              TEXT PRIMARY KEY,
  order_id        TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  charge_id       TEXT REFERENCES payment_charges(id) ON DELETE SET NULL,
  source          TEXT NOT NULL
                    CHECK (source IN ('mercadopago_poll', 'admin_declaration', 'manual')),
  provider_status TEXT,
  amount_cents    INTEGER,
  payload_hash    TEXT,
  signature_ok    INTEGER CHECK (signature_ok IN (0, 1)),
  actor           TEXT NOT NULL CHECK (actor IN ('human', 'agent', 'system', 'provider')),
  actor_ref       TEXT,
  run_id          TEXT,
  ts              INTEGER NOT NULL
) STRICT;

CREATE INDEX idx_payment_events_order ON payment_events(order_id, ts);

INSERT INTO schema_migrations (version, applied_at)
VALUES (2, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
