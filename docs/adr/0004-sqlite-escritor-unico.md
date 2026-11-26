# ADR 0004 — SQLite local, escritor único

**Status:** aceito

## Contexto

"Na ponta" significa operar sem internet, com dado do restaurante sob controle do dono. Múltiplos escritores (servidor local, agente, companion) geram corrida e corrupção lógica.

## Decisão

SQLite em WAL é a fonte da verdade, mantido pelo companion. **Somente o core escreve.** Clientes locais e OpenCode chamam tools; nunca abrem o banco.

## Consequências

- Transações e invariantes (preço, estado, idempotência de impressão) ficam em um só lugar.
- Backup = copiar arquivo com checkpoint; export = `change_log`.
- Dinheiro em centavos inteiros; IDs UUIDv7 gerados na aplicação; instantes em epoch ms.
- Multi-estação (fase futura) exige repensar o escritor único — decisão adiada de propósito.
