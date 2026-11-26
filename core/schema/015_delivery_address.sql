-- 015_delivery_address.sql — endereço antes da cozinha e entrega humanizada

BEGIN;

ALTER TABLE orders ADD COLUMN fulfillment TEXT
  CHECK (fulfillment IN ('delivery', 'pickup') OR fulfillment IS NULL);
ALTER TABLE orders ADD COLUMN address_pending INTEGER NOT NULL DEFAULT 0
  CHECK (address_pending IN (0, 1));

ALTER TABLE addresses ADD COLUMN reference TEXT;
ALTER TABLE addresses ADD COLUMN access_notes TEXT;

CREATE INDEX idx_orders_address_pending ON orders(address_pending, status);

INSERT INTO schema_migrations (version, applied_at)
VALUES (15, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
