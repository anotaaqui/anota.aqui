# Release

## Binário único do companion

```powershell
cd core
bun run build:exe
```

Resultado:

```
core/dist/anota-core.exe
core/dist/SHA256SUMS
```

O script imprime `sha256`, tamanho e alvo. Para outro alvo:

```powershell
$env:ANOTA_TARGET = "bun-linux-x64"; bun run build:exe.ts
```

### Verificar

```powershell
Get-FileHash .\dist\anota-core.exe -Algorithm SHA256
Get-Content .\dist\SHA256SUMS
```

```bash
sha256sum -c SHA256SUMS
```

### Limites

- O binário **não é assinado** (Authenticode). No Windows, o SmartScreen pode avisar. Assinatura entra quando houver certificado.
- O hash garante integridade do artefato publicado, **não** build reproduzível bit a bit.
- Tamanho típico: ~115 MB (runtime Bun embutido).
- As migrações SQL são embutidas no bundle. Ao adicionar uma migração, rode `bun run embed:migrations`; o CI falha se `migrations.bundled.ts` estiver defasado.

## Publicar repositório público — checklist

Antes de tornar público:

- [ ] **Marca**: concluir a busca de anterioridade (`docs/adr/0008-nome-anota-aqui.md`). O nome atual é próximo de um concorrente direto.
- [ ] Licença definida (MIT incluída; trocar se necessário).
- [ ] `SECURITY.md` com canal de relato.
- [ ] CI verde em `main` (`.github/workflows/ci.yml`).
- [ ] Nenhum segredo versionado: `git log -p | rg -i "token|secret|api[_-]?key"`.
- [ ] `.gitignore` cobrindo `data/`, `dist/`, `node_modules/`, `*.sqlite`.
- [ ] Branch protection + revisão obrigatória.
- [ ] Tags assinadas (`git tag -s`).
- [ ] Releases anexando `anota-core.exe` + `SHA256SUMS`.

## Versionamento de release

- `VERSION` e `core/src/version.ts` andam juntos.
- Extensão tem versão própria em `extension/manifest.json`.
- Tag por marco executável (`v0.1.0-dev.N`), anotada.
