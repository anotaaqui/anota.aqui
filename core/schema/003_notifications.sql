-- 003_notifications.sql — avisos ao cliente e acompanhamento do pedido

BEGIN;

ALTER TABLE orders ADD COLUMN tracking_token TEXT;
ALTER TABLE orders ADD COLUMN eta_minutes INTEGER;

UPDATE orders
SET tracking_token = lower(hex(randomblob(16)))
WHERE tracking_token IS NULL;

CREATE UNIQUE INDEX uq_orders_tracking ON orders(tracking_token);

ALTER TABLE outbox_items ADD COLUMN event_key TEXT;

CREATE UNIQUE INDEX uq_outbox_event
  ON outbox_items(order_id, event_key)
  WHERE event_key IS NOT NULL;

INSERT INTO schema_migrations (version, applied_at)
VALUES (3, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
