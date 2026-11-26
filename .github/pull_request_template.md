## Resumo

<!-- O que muda e por quê -->

## Tipo

- [ ] feat
- [ ] fix
- [ ] docs
- [ ] test
- [ ] refactor
- [ ] chore

## Verificação

- [ ] `python -m pytest -q` (em `python/`)
- [ ] `python tools/validate.py`
- [ ] `python tools/check-invariants.py`
- [ ] `cd core && bun test` (quando tocar no legado)

## Checklist

- [ ] Migração nova quando o schema mudou
- [ ] Contrato MCP atualizado quando uma tool mudou
- [ ] `CHANGELOG.md` atualizado
- [ ] Nenhum segredo, token ou dado local versionado
- [ ] Invariantes de `SECURITY.md` preservados
