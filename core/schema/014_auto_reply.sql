-- 014_auto_reply.sql — respostas automáticas auditáveis

BEGIN;

CREATE TABLE auto_reply_log (
  message_id TEXT PRIMARY KEY,
  thread_id  TEXT NOT NULL,
  mode       TEXT NOT NULL CHECK (mode IN ('heuristic', 'llm')),
  kind       TEXT,
  body       TEXT,
  status     TEXT NOT NULL CHECK (status IN ('queued', 'sent', 'skipped', 'error')),
  error      TEXT,
  created_at INTEGER NOT NULL,
  sent_at    INTEGER
) STRICT;

CREATE INDEX idx_auto_reply_log_created ON auto_reply_log(created_at);

INSERT INTO schema_migrations (version, applied_at)
VALUES (14, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
