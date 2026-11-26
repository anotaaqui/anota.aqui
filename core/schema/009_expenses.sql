-- 009_expenses.sql — gestão de gastos: categorias, fornecedores, regras e saídas

BEGIN;

CREATE TABLE expense_categories (
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL UNIQUE,
  slug       TEXT NOT NULL UNIQUE,
  sort       INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
) STRICT;

CREATE TABLE expense_vendors (
  id                  TEXT PRIMARY KEY,
  name                TEXT NOT NULL,
  normalized_name     TEXT NOT NULL,
  document            TEXT,
  document_type       TEXT CHECK (document_type IN ('CNPJ', 'CPF') OR document_type IS NULL),
  person_type         TEXT NOT NULL DEFAULT 'unknown'
                      CHECK (person_type IN ('pj', 'pf', 'unknown')),
  default_category_id TEXT REFERENCES expense_categories(id) ON DELETE SET NULL,
  created_at          INTEGER NOT NULL,
  updated_at          INTEGER NOT NULL
) STRICT;

CREATE UNIQUE INDEX uq_expense_vendors_document
  ON expense_vendors(document) WHERE document IS NOT NULL;
CREATE INDEX idx_expense_vendors_name ON expense_vendors(normalized_name);

CREATE TABLE expense_rules (
  id          TEXT PRIMARY KEY,
  pattern     TEXT NOT NULL,
  category_id TEXT NOT NULL REFERENCES expense_categories(id) ON DELETE CASCADE,
  vendor_id   TEXT REFERENCES expense_vendors(id) ON DELETE SET NULL,
  priority    INTEGER NOT NULL DEFAULT 50,
  active      INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
  created_at  INTEGER NOT NULL
) STRICT;

CREATE INDEX idx_expense_rules_active ON expense_rules(active, priority);

CREATE TABLE expenses (
  id                     TEXT PRIMARY KEY,
  provider               TEXT NOT NULL DEFAULT 'manual'
                         CHECK (provider IN ('manual', 'mercadopago_csv')),
  provider_id            TEXT,
  status                 TEXT NOT NULL DEFAULT 'approved',
  amount_cents           INTEGER NOT NULL CHECK (amount_cents > 0),
  currency               TEXT NOT NULL DEFAULT 'BRL',
  description            TEXT NOT NULL,
  operation_type         TEXT,
  payment_method         TEXT,
  counterparty_name      TEXT,
  counterparty_document  TEXT,
  counterparty_document_type TEXT
                         CHECK (counterparty_document_type IN ('CNPJ', 'CPF') OR counterparty_document_type IS NULL),
  person_type            TEXT NOT NULL DEFAULT 'unknown'
                         CHECK (person_type IN ('pj', 'pf', 'unknown')),
  counterparty_bank      TEXT,
  category_id            TEXT REFERENCES expense_categories(id) ON DELETE SET NULL,
  vendor_id              TEXT REFERENCES expense_vendors(id) ON DELETE SET NULL,
  category_source        TEXT NOT NULL DEFAULT 'none'
                         CHECK (category_source IN ('rule', 'manual', 'vendor', 'none')),
  notes                  TEXT,
  date                   INTEGER NOT NULL,
  environment            TEXT NOT NULL DEFAULT 'production'
                         CHECK (environment IN ('production', 'test')),
  raw_hash               TEXT,
  synced_at              INTEGER,
  created_at             INTEGER NOT NULL,
  updated_at             INTEGER NOT NULL
) STRICT;

CREATE UNIQUE INDEX uq_expenses_provider
  ON expenses(provider, provider_id) WHERE provider_id IS NOT NULL;
CREATE INDEX idx_expenses_date ON expenses(date);
CREATE INDEX idx_expenses_category ON expenses(category_id);
CREATE INDEX idx_expenses_vendor ON expenses(vendor_id);

-- categorias iniciais (dados de referência, não simulação)
INSERT INTO expense_categories (id, name, slug, sort, created_at, updated_at) VALUES
  ('cat_insumos',     'Insumos',                  'insumos',     10, CAST(strftime('%s', 'now') AS INTEGER) * 1000, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('cat_bebidas',     'Bebidas',                  'bebidas',     20, CAST(strftime('%s', 'now') AS INTEGER) * 1000, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('cat_embalagens',  'Embalagens e descartáveis','embalagens',  30, CAST(strftime('%s', 'now') AS INTEGER) * 1000, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('cat_pessoal',     'Pessoal',                  'pessoal',     40, CAST(strftime('%s', 'now') AS INTEGER) * 1000, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('cat_impostos',    'Impostos e taxas',         'impostos',    50, CAST(strftime('%s', 'now') AS INTEGER) * 1000, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('cat_aluguel',     'Aluguel e utilidades',     'aluguel',     60, CAST(strftime('%s', 'now') AS INTEGER) * 1000, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('cat_marketing',   'Marketing',                'marketing',   70, CAST(strftime('%s', 'now') AS INTEGER) * 1000, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('cat_manutencao',  'Manutenção',               'manutencao',  80, CAST(strftime('%s', 'now') AS INTEGER) * 1000, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('cat_transporte',  'Transporte e entregas',    'transporte',  90, CAST(strftime('%s', 'now') AS INTEGER) * 1000, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('cat_outros',      'Outros',                   'outros',     100, CAST(strftime('%s', 'now') AS INTEGER) * 1000, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

-- regras iniciais por palavra-chave (o operador pode editar)
INSERT INTO expense_rules (id, pattern, category_id, priority, active, created_at) VALUES
  ('rule_bebida',      'bebida',        'cat_bebidas',    90, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_cerveja',     'cerveja',       'cat_bebidas',    90, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_refrigerante','refrigerante',  'cat_bebidas',    90, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_ambev',       'ambev',         'cat_bebidas',    90, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_coca',        'coca cola',     'cat_bebidas',    90, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_distribuidora','distribuidora', 'cat_bebidas',    60, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_embalagem',   'embalagem',     'cat_embalagens', 80, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_sacola',      'sacola',        'cat_embalagens', 80, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_descartavel', 'descartavel',   'cat_embalagens', 80, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_aluguel',     'aluguel',       'cat_aluguel',    80, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_condominio',  'condominio',    'cat_aluguel',    80, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_energia',     'energia',       'cat_aluguel',    80, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_internet',    'internet',      'cat_aluguel',    80, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_imposto',     'imposto',       'cat_impostos',   85, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_icms',        'icms',          'cat_impostos',   85, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_salario',     'salario',       'cat_pessoal',    85, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_folha',       'folha',         'cat_pessoal',    85, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_diaria',      'diaria',        'cat_pessoal',    70, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_manutencao',  'manutencao',    'cat_manutencao', 80, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_conserto',    'conserto',      'cat_manutencao', 80, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_marketing',   'marketing',     'cat_marketing',  80, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_anuncio',     'anuncio',       'cat_marketing',  80, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_frete',       'frete',         'cat_transporte', 75, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000),
  ('rule_combustivel', 'combustivel',   'cat_transporte', 75, 1, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

INSERT INTO schema_migrations (version, applied_at)
VALUES (9, CAST(strftime('%s', 'now') AS INTEGER) * 1000);

COMMIT;
