# Roadmap

## Migração de runtime (Python)

- [x] ADR 0011 e congelamento do TS em `v0.1.0-dev.4`
- [x] Domínio puro portado (IDs, dinheiro, FSM) — 28 testes verdes
- [x] Banco, migrações e repositórios (pedidos, caixa de saída)
- [x] Pagamentos (Mercado Pago + declaração do administrador)
- [x] Servidor MCP em Python (caixa de saída, clientes, temas, pagamentos)
- [x] Leitura do WhatsApp via WebDriver BiDi no companion
- [x] Instalação pelo código; instalador/PyInstaller removidos em 05/12/2026
- [ ] Remover TS após paridade e taguear `v0.2.0`

## Pagamentos

- [x] Política manual/MP com regra dura no banco
- [x] Declaração do administrador exposta à LLM só quando permitida
- [x] Adaptador Mercado Pago com polling e idempotência
- [x] Painel dedicado do Mercado Pago (histórico, KPIs, filtros)
- [x] Notificações em tempo real de Pix recebido
- [x] Notificações clicáveis, com remoção individual e limpeza total
- [x] Dados do pagador (nome, documento, telefone, banco, ID) no histórico e no modal
- [x] Modal de recebimento de Pix com toggle em Ajustes
- [x] Avisos automáticos ao cliente e página de acompanhamento
- [x] Painel de gastos com categorias, fornecedores e regras automáticas
- [x] Importação do extrato Dinheiro em conta (CSV) e lançamento manual
- [x] Separação pessoa jurídica/física e categoria obrigatória para CNPJ
- [x] Importação de cardápio do KiCardápio (mesclar, substituir, duplicar) com imagens
- [x] Leitura da conversa aberta do WhatsApp Web com triagem por regras no console
- [x] Leitura via WebDriver BiDi e triagem LLM configurável (DeepSeek)
- [x] Sugestão de resposta com LLM e preenchimento do campo via BiDi
- [ ] Geração automática do relatório de gastos via API
- [x] Console local do produto (Pedidos, Cozinha, Mensagens, Cardápio, Pagamentos, Gastos)
- [x] Temas de interface (paleta, textura e tipografia)
- [ ] Cobrança Pix estática para o modo manual
- [ ] Webhook (fora do MVP)

## F0 — Spikes (em andamento)

- [x] Fundação do repositório e versionamento
- [x] DDL inicial + contratos MCP da caixa de saída
- [x] Spike: renderizador ESC/POS + preview 48 colunas + auto-teste
- [x] Spike: envio RAW via spooler (dry-run validado; hardware pendente)
- [x] Verificador do invariante "nunca envia"
- [x] Leitura real do WhatsApp Web via BiDi com data completa e telefone
- [ ] Validar RAW em impressora térmica física (Elgin/Epson/Bematech)

**Portão de saída:** se a leitura do WhatsApp Web ficar instável, o produto degrada para entrada manual, sem perder o fluxo. Se o RAW falhar, cai para TCP 9100.

## F1 — Core

- [x] Migrações aplicadas + repositório de pedidos e caixa de saída
- [x] FSM do pedido com guardas e eventos
- [x] Preço em centavos + totais no core
- [x] Servidor MCP da caixa de saída (clientes, temas, outbox)
- [ ] Tools MCP de pedidos, cardápio e impressão
- [ ] Importação assistida de cardápio
- [x] Testes de domínio (48 verdes)
- [x] Binário `anota-core` com hash

## F2 — Console + KDS

- [x] Console local com views (Visão geral · Pedidos · KDS · Mensagens · Cardápio · Pagamentos)
- [x] Estados visuais da caixa de saída com "Preparar e copiar"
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
- [x] CI de testes, schema, contratos e invariantes (`.github/workflows/ci.yml`)
- [x] Binário único do companion com SHA256 (`bun run build:exe`)
- [x] Instalação pelo código e `scripts/start-all.ps1` (instalador removido em 05/12/2026)
- [ ] Assinatura Authenticode do companion (quando houver binário)
- [x] Repositório público (05/12/2026)
