-- 012_ai_triage.sql — triagem por LLM (DeepSeek) configurável

BEGIN;

CREATE TABLE ai_settings (
  id                 INTEGER PRIMARY KEY CHECK (id = 1),
  enabled            INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0, 1)),
  provider           TEXT NOT NULL DEFAULT 'deepseek',
  model              TEXT NOT NULL DEFAULT 'deepseek-chat',
  base_url           TEXT NOT NULL DEFAULT 'https://api.deepseek.com',
  api_key_ciphertext TEXT,
  api_key_hint       TEXT,
  last_error         TEXT,
  last_run_at        INTEGER,
  updated_at         INTEGER NOT NULL
) STRICT;

INSERT INTO ai_settings (id, enabled, provider, model, base_url, updated_at)
VALUES (1, 0, 'deepseek', 'deepseek-chat', 'https://api.deepseek.com',
        CAST(strftime('%s', 'now') AS INTEGER) * 1000);

ALTER TABLE whatsapp_messages ADD COLUMN classifier TEXT NOT NULL DEFAULT 'rules'
  CHECK (classifier IN ('rules', 'llm'));
ALTER TABLE whatsapp_messages ADD COLUMN llm_status TEXT NOT NULL DEFAULT 'none'
  CHECK (llm_status IN ('none', 'pending', 'done', 'error'));
ALTER TABLE whatsapp_messages ADD COLUMN llm_error TEXT;
ALTER TABLE whatsapp_messages ADD COLUMN llm_summary TEXT;
ALTER TABLE whatsapp_messages ADD COLUMN llm_at INTEGER;

CREATE INDEX idx_whatsapp_messages_llm
  ON whatsapp_messages(llm_status, created_at);

INSERT INTO schema_migrations (version, applied_at)
VALUES (12, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
