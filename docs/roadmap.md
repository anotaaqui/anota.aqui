# Roadmap

## F0 — Spikes (em andamento)

- [x] Fundação do repositório e versionamento
- [x] DDL inicial + contratos MCP da caixa de saída
- [x] Spike: renderizador ESC/POS + preview 48 colunas + auto-teste
- [x] Spike: envio RAW via spooler (dry-run validado; hardware pendente)
- [x] Spike: composição no campo (fixture 12/12 em Chromium)
- [x] Verificador do invariante "nunca envia"
- [ ] Validar composição no Firefox e no WhatsApp Web real (exige sessão logada)
- [ ] Validar RAW em impressora térmica física (Elgin/Epson/Bematech)
- [ ] Medir taxa de acerto da detecção de "enviada"

**Portão de saída:** se a inserção no WhatsApp Web for instável, o produto degrada para "somente clipboard" sem perder o fluxo. Se o RAW falhar, cai para TCP 9100.

## F1 — Core

- [ ] Migrações aplicadas + camada de repositório
- [ ] FSM do pedido com guardas e eventos
- [ ] Motor de preço (centavos, adicionais, taxas por zona)
- [ ] Servidor MCP (`outbox`, `orders`, `menu`, `print`)
- [ ] Importação assistida de cardápio
- [ ] Testes de domínio

## F2 — Console + KDS

- [ ] Aba da extensão com views (Outbox · Pedidos · KDS · Cardápio)
- [ ] Single-flight de composição + estados visuais
- [ ] Gate de pagamento manual
- [ ] KDS por setor com timers e som

## F3 — Impressão

- [ ] Roteamento por item e modificador
- [ ] Templates por setor, N vias, reimpressão idempotente
- [ ] Diagnóstico e retry

## F4 — Agentes

- [ ] Skills (menu, pedido, pagamento, despacho, status, impressora, fechamento)
- [ ] Política de aprovação + auditoria por `run_id`
- [ ] Scripts versionados

## F5 — Hardening

- [ ] Testes de contrato do invariante no CI
- [ ] Empacotamento e assinatura (AMO)
- [ ] Justificativa de `nativeMessaging` para revisão
