-- 005_alerts.sql — central de notificações em tempo real

BEGIN;

CREATE TABLE notifications (
  id           TEXT PRIMARY KEY,
  kind         TEXT NOT NULL CHECK (kind IN ('mp_pix', 'system')),
  ref          TEXT,
  title        TEXT NOT NULL,
  body         TEXT NOT NULL,
  payload_json TEXT,
  created_at   INTEGER NOT NULL,
  read_at      INTEGER
) STRICT;

CREATE UNIQUE INDEX uq_notifications_ref
  ON notifications(kind, ref)
  WHERE ref IS NOT NULL;

CREATE INDEX idx_notifications_created ON notifications(created_at);

INSERT INTO schema_migrations (version, applied_at)
VALUES (5, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
