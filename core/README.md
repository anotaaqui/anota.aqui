# anota-core

Companion local: SQLite, FSM do pedido, preço, fila de impressão, MCP.

Regras:

- **escritor único** (ADR 0004);
- dinheiro em centavos inteiros;
- instantes em epoch ms;
- toda transição gera evento append-only.

## Rodar

```powershell
cd core
bun install
bun run embed:migrations   # após adicionar/alterar schema
bun test
bun run migrate data/anota.sqlite
bun run build:exe          # binário único + SHA256SUMS
```

## Migrações

`core/schema/NNN_nome.sql`, aplicadas em ordem. Cada arquivo é responsável por inserir sua própria linha em `schema_migrations`. Nunca editar uma migração já publicada: criar a próxima.

O binário compilado não lê o diretório `schema/`, então as migrações são embutidas em `src/migrations.bundled.ts` (gerado). `bun run check:migrations` falha se o arquivo estiver defasado — rode antes de commitar.

## Layout

```
src/db.ts                  abertura + migrações
src/migrations.bundled.ts  GERADO — não editar
src/ids.ts                 UUIDv7
src/money.ts               centavos e BRL
src/orders/fsm.ts          máquina de estados pura
src/orders/repo.ts         criação, transição e confirmação de pagamento
src/outbox/repo.ts         caixa de saída por tema
src/cli/anota.ts           entrypoint do binário
src/cli/migrate.ts         CLI de migração
scripts/embed-migrations.ts
scripts/build-exe.ts
tests/                     bun:test
```
