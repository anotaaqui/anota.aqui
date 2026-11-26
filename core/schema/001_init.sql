-- 001_init.sql — modelo de dados inicial (SQLite 3.37+, STRICT)
-- Convenções: dinheiro em centavos (INTEGER), instantes em epoch ms (INTEGER),
-- IDs TEXT (UUIDv7 gerado na aplicação), booleanos 0/1.

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

BEGIN;

CREATE TABLE schema_migrations (
  version    INTEGER PRIMARY KEY,
  applied_at INTEGER NOT NULL
) STRICT;

CREATE TABLE settings (
  key        TEXT PRIMARY KEY,
  value      TEXT NOT NULL,
  updated_at INTEGER NOT NULL
) STRICT;

CREATE TABLE store (
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL,
  timezone   TEXT NOT NULL DEFAULT 'America/Sao_Paulo',
  currency   TEXT NOT NULL DEFAULT 'BRL',
  phone_e164 TEXT,
  address_json TEXT,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
) STRICT;

CREATE TABLE operating_hours (
  id         TEXT PRIMARY KEY,
  weekday    INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6),
  opens_min  INTEGER NOT NULL CHECK (opens_min BETWEEN 0 AND 1439),
  closes_min INTEGER NOT NULL CHECK (closes_min BETWEEN 1 AND 1440),
  UNIQUE (weekday, opens_min, closes_min),
  CHECK (closes_min > opens_min)
) STRICT;

-- ── catálogo ────────────────────────────────────────────────────────────────
CREATE TABLE stations (
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL,
  slug       TEXT NOT NULL UNIQUE,
  kind       TEXT NOT NULL CHECK (kind IN ('kitchen','bar','assembly','expediter')),
  active     INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
  sort       INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
) STRICT;

CREATE TABLE categories (
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL,
  slug       TEXT NOT NULL UNIQUE,
  sort       INTEGER NOT NULL DEFAULT 0,
  active     INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
) STRICT;

CREATE TABLE items (
  id          TEXT PRIMARY KEY,
  category_id TEXT NOT NULL REFERENCES categories(id),
  name        TEXT NOT NULL,
  description TEXT,
  price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
  station_id  TEXT REFERENCES stations(id),
  active      INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
  sort        INTEGER NOT NULL DEFAULT 0,
  image_path  TEXT,
  created_at  INTEGER NOT NULL,
  updated_at  INTEGER NOT NULL
) STRICT;

CREATE TABLE modifier_groups (
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL,
  min_select INTEGER NOT NULL DEFAULT 0 CHECK (min_select >= 0),
  max_select INTEGER NOT NULL DEFAULT 1 CHECK (max_select >= 1),
  required   INTEGER NOT NULL DEFAULT 0 CHECK (required IN (0,1)),
  sort       INTEGER NOT NULL DEFAULT 0,
  CHECK (max_select >= min_select)
) STRICT;

CREATE TABLE modifiers (
  id          TEXT PRIMARY KEY,
  group_id    TEXT NOT NULL REFERENCES modifier_groups(id) ON DELETE CASCADE,
  name        TEXT NOT NULL,
  price_cents INTEGER NOT NULL DEFAULT 0 CHECK (price_cents >= 0),
  station_id  TEXT REFERENCES stations(id),
  active      INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
  sort        INTEGER NOT NULL DEFAULT 0
) STRICT;

CREATE TABLE item_modifier_groups (
  item_id  TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  group_id TEXT NOT NULL REFERENCES modifier_groups(id) ON DELETE CASCADE,
  sort     INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (item_id, group_id)
) STRICT;

CREATE TABLE tags (
  id   TEXT PRIMARY KEY,
  slug TEXT NOT NULL UNIQUE,
  label TEXT NOT NULL
) STRICT;

CREATE TABLE item_tags (
  item_id TEXT NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  tag_id  TEXT NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
  PRIMARY KEY (item_id, tag_id)
) STRICT;

-- Disponibilidade por dia/horário; subject pode ser categoria ou item.
CREATE TABLE availability (
  id           TEXT PRIMARY KEY,
  subject_type TEXT NOT NULL CHECK (subject_type IN ('category','item')),
  subject_id   TEXT NOT NULL,
  weekday      INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6),
  from_min     INTEGER NOT NULL CHECK (from_min BETWEEN 0 AND 1439),
  to_min       INTEGER NOT NULL CHECK (to_min BETWEEN 1 AND 1440),
  CHECK (to_min > from_min)
) STRICT;

-- ── clientes e entrega ──────────────────────────────────────────────────────
CREATE TABLE customers (
  id              TEXT PRIMARY KEY,
  name            TEXT,
  phone_e164      TEXT NOT NULL UNIQUE,
  notes           TEXT,
  marketing_opt_in INTEGER NOT NULL DEFAULT 0 CHECK (marketing_opt_in IN (0,1)),
  created_at      INTEGER NOT NULL,
  updated_at      INTEGER NOT NULL
) STRICT;

CREATE TABLE zones (
  id              TEXT PRIMARY KEY,
  name            TEXT NOT NULL,
  kind            TEXT NOT NULL CHECK (kind IN ('district','radius')),
  fee_cents       INTEGER NOT NULL DEFAULT 0 CHECK (fee_cents >= 0),
  min_order_cents INTEGER NOT NULL DEFAULT 0 CHECK (min_order_cents >= 0),
  radius_km       REAL,
  center_lat      REAL,
  center_lng      REAL,
  geojson         TEXT,
  active          INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
  created_at      INTEGER NOT NULL,
  updated_at      INTEGER NOT NULL
) STRICT;

CREATE TABLE addresses (
  id          TEXT PRIMARY KEY,
  customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
  label       TEXT,
  street      TEXT NOT NULL,
  number      TEXT,
  complement  TEXT,
  district    TEXT,
  city        TEXT,
  state       TEXT,
  postal_code TEXT,
  lat         REAL,
  lng         REAL,
  zone_id     TEXT REFERENCES zones(id),
  created_at  INTEGER NOT NULL,
  updated_at  INTEGER NOT NULL
) STRICT;

-- ── pedidos ─────────────────────────────────────────────────────────────────
CREATE TABLE orders (
  id                 TEXT PRIMARY KEY,
  number             INTEGER NOT NULL UNIQUE,
  customer_id        TEXT NOT NULL REFERENCES customers(id),
  channel            TEXT NOT NULL CHECK (channel IN ('whatsapp','panel','qr','phone')),
  status             TEXT NOT NULL CHECK (status IN (
                       'draft','quoted','awaiting_payment','paid_confirmed',
                       'dispatched','in_production','ready','out_for_delivery',
                       'delivered','picked_up','canceled','refunded')),
  subtotal_cents     INTEGER NOT NULL DEFAULT 0 CHECK (subtotal_cents >= 0),
  delivery_fee_cents INTEGER NOT NULL DEFAULT 0 CHECK (delivery_fee_cents >= 0),
  discount_cents     INTEGER NOT NULL DEFAULT 0 CHECK (discount_cents >= 0),
  total_cents        INTEGER NOT NULL DEFAULT 0 CHECK (total_cents >= 0),
  payment_method     TEXT CHECK (payment_method IN ('pix_static','cash','card','stripe')),
  payment_status     TEXT NOT NULL DEFAULT 'pending'
                       CHECK (payment_status IN ('pending','confirmed','refunded')),
  address_id         TEXT REFERENCES addresses(id),
  zone_id            TEXT REFERENCES zones(id),
  scheduled_for      INTEGER,
  notes              TEXT,
  created_by         TEXT,
  created_at         INTEGER NOT NULL,
  updated_at         INTEGER NOT NULL,
  CHECK (total_cents = subtotal_cents + delivery_fee_cents - discount_cents)
) STRICT;

CREATE TABLE order_items (
  id               TEXT PRIMARY KEY,
  order_id         TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  item_id          TEXT REFERENCES items(id),
  name_snapshot    TEXT NOT NULL,
  unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents >= 0),
  qty              INTEGER NOT NULL CHECK (qty > 0),
  notes            TEXT,
  station_id       TEXT REFERENCES stations(id),
  status           TEXT NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending','in_progress','done','voided')),
  created_at       INTEGER NOT NULL
) STRICT;

CREATE TABLE order_item_modifiers (
  id            TEXT PRIMARY KEY,
  order_item_id TEXT NOT NULL REFERENCES order_items(id) ON DELETE CASCADE,
  modifier_id   TEXT REFERENCES modifiers(id),
  name_snapshot TEXT NOT NULL,
  price_cents   INTEGER NOT NULL DEFAULT 0 CHECK (price_cents >= 0),
  qty           INTEGER NOT NULL DEFAULT 1 CHECK (qty > 0)
) STRICT;

CREATE TABLE order_events (
  id          TEXT PRIMARY KEY,
  order_id    TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  from_status TEXT,
  to_status   TEXT NOT NULL,
  actor       TEXT NOT NULL CHECK (actor IN ('human','agent','system')),
  actor_ref   TEXT,
  run_id      TEXT,
  ts          INTEGER NOT NULL,
  meta_json   TEXT
) STRICT;

CREATE TABLE payments (
  id                    TEXT PRIMARY KEY,
  order_id              TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  method                TEXT NOT NULL CHECK (method IN ('pix_static','cash','card','stripe')),
  amount_cents          INTEGER NOT NULL CHECK (amount_cents >= 0),
  status                TEXT NOT NULL DEFAULT 'pending'
                          CHECK (status IN ('pending','confirmed','refunded')),
  confirmed_by          TEXT,
  evidence_ref          TEXT,
  stripe_payment_intent TEXT,
  created_at            INTEGER NOT NULL,
  confirmed_at          INTEGER
) STRICT;

-- ── caixa de saída ──────────────────────────────────────────────────────────
CREATE TABLE themes (
  id            TEXT PRIMARY KEY,
  slug          TEXT NOT NULL UNIQUE,
  name          TEXT NOT NULL,
  sla_minutes   INTEGER NOT NULL CHECK (sla_minutes > 0),
  priority      INTEGER NOT NULL DEFAULT 50,
  insert_allowed INTEGER NOT NULL DEFAULT 1 CHECK (insert_allowed IN (0,1)),
  active        INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1))
) STRICT;

CREATE TABLE message_templates (
  id             TEXT PRIMARY KEY,
  theme_id       TEXT NOT NULL REFERENCES themes(id) ON DELETE CASCADE,
  slug           TEXT NOT NULL,
  name           TEXT NOT NULL,
  body           TEXT NOT NULL,
  variables_json TEXT,
  active         INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
  UNIQUE (theme_id, slug)
) STRICT;

CREATE TABLE whatsapp_threads (
  id              TEXT PRIMARY KEY,
  customer_id     TEXT NOT NULL UNIQUE REFERENCES customers(id) ON DELETE CASCADE,
  phone_e164      TEXT NOT NULL UNIQUE,
  last_inbound_at INTEGER,
  last_outbound_at INTEGER,
  last_seen_at    INTEGER,
  created_at      INTEGER NOT NULL,
  updated_at      INTEGER NOT NULL
) STRICT;

CREATE TABLE outbox_items (
  id             TEXT PRIMARY KEY,
  theme_id       TEXT NOT NULL REFERENCES themes(id),
  customer_id    TEXT NOT NULL REFERENCES customers(id),
  thread_id      TEXT REFERENCES whatsapp_threads(id),
  order_id       TEXT REFERENCES orders(id),
  template_id    TEXT REFERENCES message_templates(id),
  body           TEXT NOT NULL,
  status         TEXT NOT NULL DEFAULT 'queued' CHECK (status IN (
                   'queued','inserting','inserted','sent','blocked','canceled','expired')),
  priority       INTEGER NOT NULL DEFAULT 50,
  attempts       INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  inserted_at    INTEGER,
  sent_at        INTEGER,
  sent_evidence  TEXT CHECK (sent_evidence IN ('manual','observed')),
  blocked_reason TEXT,
  expires_at     INTEGER,
  run_id         TEXT,
  created_at     INTEGER NOT NULL,
  updated_at     INTEGER NOT NULL,
  CHECK (status <> 'sent'   OR sent_at IS NOT NULL),
  CHECK (status <> 'blocked' OR blocked_reason IS NOT NULL)
) STRICT;

CREATE TABLE outbox_events (
  id          TEXT PRIMARY KEY,
  item_id     TEXT NOT NULL REFERENCES outbox_items(id) ON DELETE CASCADE,
  from_status TEXT,
  to_status   TEXT NOT NULL,
  actor       TEXT NOT NULL CHECK (actor IN ('human','agent','system')),
  actor_ref   TEXT,
  run_id      TEXT,
  ts          INTEGER NOT NULL,
  meta_json   TEXT
) STRICT;

-- ── impressão ───────────────────────────────────────────────────────────────
CREATE TABLE printers (
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL,
  transport  TEXT NOT NULL CHECK (transport IN ('raw_spooler','tcp9100','serial')),
  target     TEXT NOT NULL,
  width_cols INTEGER NOT NULL DEFAULT 48 CHECK (width_cols BETWEEN 30 AND 80),
  station_id TEXT REFERENCES stations(id),
  active     INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
) STRICT;

CREATE TABLE print_templates (
  id               TEXT PRIMARY KEY,
  name             TEXT NOT NULL,
  station_id       TEXT REFERENCES stations(id),
  width_cols       INTEGER NOT NULL DEFAULT 48 CHECK (width_cols BETWEEN 30 AND 80),
  copies           INTEGER NOT NULL DEFAULT 1 CHECK (copies >= 1),
  group_identical  INTEGER NOT NULL DEFAULT 1 CHECK (group_identical IN (0,1)),
  show_prices      INTEGER NOT NULL DEFAULT 0 CHECK (show_prices IN (0,1)),
  header           TEXT,
  footer           TEXT,
  active           INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1))
) STRICT;

CREATE TABLE print_jobs (
  id           TEXT PRIMARY KEY,
  order_id     TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  station_id   TEXT NOT NULL REFERENCES stations(id),
  template_id  TEXT NOT NULL REFERENCES print_templates(id),
  revision     INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
  status       TEXT NOT NULL DEFAULT 'queued' CHECK (status IN (
                 'queued','printing','printed','failed','canceled')),
  payload_path TEXT,
  preview      TEXT,
  error        TEXT,
  attempts     INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  created_at   INTEGER NOT NULL,
  printed_at   INTEGER,
  UNIQUE (order_id, station_id, revision)
) STRICT;

-- ── agentes e auditoria ─────────────────────────────────────────────────────
CREATE TABLE agent_runs (
  id         TEXT PRIMARY KEY,
  session_id TEXT,
  agent      TEXT NOT NULL,
  skill      TEXT,
  model      TEXT,
  status     TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running','ok','error')),
  started_at INTEGER NOT NULL,
  ended_at   INTEGER,
  tokens_in  INTEGER NOT NULL DEFAULT 0,
  tokens_out INTEGER NOT NULL DEFAULT 0
) STRICT;

CREATE TABLE tool_calls (
  id          TEXT PRIMARY KEY,
  run_id      TEXT REFERENCES agent_runs(id) ON DELETE SET NULL,
  tool        TEXT NOT NULL,
  args_hash   TEXT NOT NULL,
  result_hash TEXT,
  ok          INTEGER NOT NULL CHECK (ok IN (0,1)),
  duration_ms INTEGER,
  ts          INTEGER NOT NULL
) STRICT;

CREATE TABLE change_log (
  id           TEXT PRIMARY KEY,
  entity       TEXT NOT NULL,
  entity_id    TEXT NOT NULL,
  op           TEXT NOT NULL CHECK (op IN ('insert','update','delete')),
  ts           INTEGER NOT NULL,
  payload_hash TEXT NOT NULL
) STRICT;

-- ── índices ─────────────────────────────────────────────────────────────────
CREATE INDEX idx_items_category       ON items(category_id, sort);
CREATE INDEX idx_modifiers_group      ON modifiers(group_id, sort);
CREATE INDEX idx_orders_status        ON orders(status, created_at);
CREATE INDEX idx_orders_customer      ON orders(customer_id, created_at);
CREATE INDEX idx_order_items_order    ON order_items(order_id);
CREATE INDEX idx_order_events_order   ON order_events(order_id, ts);
CREATE INDEX idx_outbox_theme_status  ON outbox_items(theme_id, status, priority, created_at);
CREATE INDEX idx_outbox_status        ON outbox_items(status, created_at);
CREATE INDEX idx_outbox_customer      ON outbox_items(customer_id, created_at);
CREATE INDEX idx_outbox_events_item   ON outbox_events(item_id, ts);
CREATE INDEX idx_print_jobs_status    ON print_jobs(status, created_at);
CREATE INDEX idx_tool_calls_run       ON tool_calls(run_id, ts);
CREATE INDEX idx_change_log_ts        ON change_log(ts);
CREATE INDEX idx_availability_subject ON availability(subject_type, subject_id, weekday);

-- ── seeds ───────────────────────────────────────────────────────────────────
INSERT INTO schema_migrations (version, applied_at)
VALUES (1, CAST(strftime('%s','now') AS INTEGER) * 1000);

INSERT INTO themes (id, slug, name, sla_minutes, priority, insert_allowed) VALUES
  ('thm_pedido',    'pedido',    'Pedido',          3,  10, 1),
  ('thm_pagamento', 'pagamento', 'Pagamento',       5,  20, 1),
  ('thm_producao',  'producao',  'Produção',        1,  30, 1),
  ('thm_entrega',   'entrega',   'Entrega',         2,  40, 1),
  ('thm_suporte',   'suporte',   'Suporte',        10,  60, 1),
  ('thm_posvenda',  'posvenda',  'Pós-venda',    1440,  80, 1);

INSERT INTO settings (key, value, updated_at) VALUES
  ('product.version', '0.1.0-dev.1', CAST(strftime('%s','now') AS INTEGER) * 1000),
  ('outbox.inserted_ttl_minutes', '30', CAST(strftime('%s','now') AS INTEGER) * 1000);

COMMIT;
