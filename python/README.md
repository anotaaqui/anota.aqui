# anota-core em Python

Área de migração: paridade com o core TypeScript congelado em `v0.1.0-dev.4`.
O TS só sai depois que os mesmos casos passarem aqui.

```powershell
cd python
python -m pytest -q
```

## Ordem da migração

1. domínio puro (IDs, dinheiro, FSM) — em andamento
2. banco e migrações
3. repositórios (pedidos, caixa de saída)
4. leitura do WhatsApp via BiDi e triagem (regras + LLM)
5. MCP e console local
6. CLI e empacotamento

## Regras

- O schema e os contratos JSON são compartilhados; não duplicar.
- Dinheiro em centavos inteiros; instantes em epoch ms.
- Nenhum caminho envia mensagem.
