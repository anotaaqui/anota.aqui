-- 004_mercadopago.sql — transações Pix da conta, independentes dos pedidos

BEGIN;

CREATE TABLE mp_transactions (
  id                 TEXT PRIMARY KEY,
  status             TEXT NOT NULL,
  status_detail      TEXT,
  amount_cents       INTEGER NOT NULL DEFAULT 0,
  fee_cents          INTEGER NOT NULL DEFAULT 0,
  net_cents          INTEGER,
  currency           TEXT NOT NULL DEFAULT 'BRL',
  description        TEXT,
  external_reference TEXT,
  order_id           TEXT REFERENCES orders(id) ON DELETE SET NULL,
  payer_email        TEXT,
  payment_method     TEXT NOT NULL DEFAULT 'pix',
  date_created       INTEGER,
  date_approved      INTEGER,
  source             TEXT NOT NULL DEFAULT 'mercadopago'
                       CHECK (source IN ('mercadopago', 'demo')),
  raw_hash           TEXT,
  synced_at          INTEGER NOT NULL
) STRICT;

CREATE INDEX idx_mp_tx_date ON mp_transactions(date_created);
CREATE INDEX idx_mp_tx_status ON mp_transactions(status);
CREATE INDEX idx_mp_tx_source ON mp_transactions(source, date_created);

CREATE TABLE mp_sync_state (
  id           INTEGER PRIMARY KEY CHECK (id = 1),
  last_sync_at INTEGER,
  last_error   TEXT
) STRICT;

INSERT INTO mp_sync_state (id) VALUES (1);

INSERT INTO schema_migrations (version, applied_at)
VALUES (4, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
