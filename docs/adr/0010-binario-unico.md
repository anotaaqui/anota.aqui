# ADR 0010 — Distribuição em binário único com hash

**Status:** aceito

## Contexto

A estação da loja é Windows e não se pode exigir Node, Bun ou toolchain instalados. O companion precisa ser copiável para uma máquina nova e executável sem preparo.

## Decisão

- Compilar com `bun build --compile --minify --target=bun-windows-x64`.
- **Embutir as migrações SQL** no bundle: o binário compilado não enxerga `core/schema/` (o `import.meta.dir` aponta para o filesystem virtual `B:\~BUN`).
- Gerar `dist/SHA256SUMS` no mesmo passo do build e publicar junto do artefato.
- Script versionado: `bun run build:exe`; gate `bun run check:migrations` impede o módulo embutido de ficar defasado.

## Consequências

- Artefato de ~115 MB (runtime embutido). Aceitável para instalação local.
- **Sem assinatura Authenticode**: o SmartScreen pode avisar. Mitigação futura: certificado de assinatura de código.
- O hash garante integridade do que foi publicado, não build reproduzível bit a bit.
- Atualização é manual (baixar, verificar hash, substituir) até existir um updater assinado.
- Repositório público: MIT + `SECURITY.md` + CI. A publicação fica condicionada à checagem de marca (ADR 0008), porque o nome atual é próximo de um concorrente direto.
