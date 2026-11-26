-- 010_catalog_source.sql — origem externa do cardápio (KiCardápio)

BEGIN;

ALTER TABLE categories ADD COLUMN source TEXT;
ALTER TABLE categories ADD COLUMN external_id TEXT;

ALTER TABLE items ADD COLUMN source TEXT;
ALTER TABLE items ADD COLUMN external_id TEXT;
ALTER TABLE items ADD COLUMN image_url TEXT;

CREATE UNIQUE INDEX uq_categories_source_external
  ON categories(source, external_id) WHERE external_id IS NOT NULL;

CREATE UNIQUE INDEX uq_items_source_external
  ON items(source, external_id) WHERE external_id IS NOT NULL;

INSERT INTO schema_migrations (version, applied_at)
VALUES (10, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
