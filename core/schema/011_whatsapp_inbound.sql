-- 011_whatsapp_inbound.sql — mensagens lidas do WhatsApp Web e triagem

BEGIN;

CREATE TABLE whatsapp_messages (
  id              TEXT PRIMARY KEY,
  thread_id       TEXT NOT NULL REFERENCES whatsapp_threads(id) ON DELETE CASCADE,
  customer_id     TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
  wa_message_id   TEXT,
  direction       TEXT NOT NULL CHECK (direction IN ('in', 'out')),
  author          TEXT,
  body            TEXT NOT NULL,
  kind            TEXT NOT NULL DEFAULT 'other'
                  CHECK (kind IN ('order', 'payment', 'question', 'complaint', 'greeting', 'other')),
  sentiment       TEXT NOT NULL DEFAULT 'neutral'
                  CHECK (sentiment IN ('positive', 'neutral', 'negative')),
  summary         TEXT,
  needs_attention INTEGER NOT NULL DEFAULT 0 CHECK (needs_attention IN (0, 1)),
  confidence      REAL NOT NULL DEFAULT 0,
  source          TEXT NOT NULL DEFAULT 'whatsapp-web',
  raw_json        TEXT,
  sent_at         INTEGER,
  created_at      INTEGER NOT NULL
) STRICT;

CREATE UNIQUE INDEX uq_whatsapp_messages_wa
  ON whatsapp_messages(wa_message_id) WHERE wa_message_id IS NOT NULL;
CREATE INDEX idx_whatsapp_messages_thread
  ON whatsapp_messages(thread_id, created_at);
CREATE INDEX idx_whatsapp_messages_kind
  ON whatsapp_messages(kind, created_at);

INSERT INTO schema_migrations (version, applied_at)
VALUES (11, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
