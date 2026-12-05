# Spec — UX/UI do turno (console, WhatsApp assistido, pedidos, KDS, Pix e temas)

**Status:** planejado (não implementado)
**Data:** 2026-12-05
**Público:** dono/operador leigo do restaurante, sob pressão no turno
**Relação:** complementa `docs/spec/whatsapp-sessao.md` (status e QR da sessão)

## 1. Objetivo

Reduzir a chance de erro humano no turno e tornar o console legível em segundos:

- separar visualmente **sugestão/rascunho** de **pedido ativo**;
- deixar **pagamento** e **preparo** inconfundíveis;
- transformar o KDS em uma tela escaneável à distância;
- mostrar **saúde local/WhatsApp** em linguagem simples, com ação direta;
- guiar o primeiro uso com demonstração e tour;
- garantir tema claro/escuro com cores semânticas consistentes;
- manter ergonomia e responsividade de balcão a monitor de cozinha.

## 2. Diagnóstico do que existe hoje

| Ponto | Hoje | Risco para leigo |
|---|---|---|
| Status do pedido | `paid_confirmed` e `dispatched` aparecem ambos como **“Novo”** (`STATUS` em `app.js`) | operador não sabe se o pedido está pago, na fila ou já enviado à cozinha |
| Rascunho × ativo | `draft`/`quoted` e pedidos pagos usam cartões/tabelas parecidos; sugestão do WhatsApp fica dentro da conversa | confundir sugestão com pedido real e mandar para a cozinha sem revisar |
| Pagamento | status aparece em telas diferentes (`Pedidos`, `Transações`, detalhe); cor pendente hardcoded (`#d64545`) | caixa e cozinha divergem sobre “já pagou?” |
| KDS | ticket mostra cliente, endereço, total, tempos por item e por etapa | excesso de informação; itens/observações perdem destaque à distância |
| WhatsApp | sessão não tem status/QR na UI (ver spec própria) | operador não sabe por que parou de ler mensagens |
| Saúde local | indicadores técnicos espalhados em Status | “o que eu faço agora?” sem resposta |
| Primeiro uso | existe demo (`?demo=1`, `/api/seed`), mas não há tour guiado | dono depende de suporte para entender o fluxo |
| Temas | 6 temas (`grafite`, `papel`, `neon`, `sálvia`, `terminal`, `céu`) | não há alternância rápida claro/escuro nem garantia de contraste semântico |
| Responsividade | exportação já validada; outras telas não têm medição | sobreposição/corte em notebook, balcão e monitor de cozinha |

## 3. Princípios

1. **Uma decisão por cartão.** Cada pedido tem uma ação primária clara; o resto é secundário.
2. **Rascunho não é pedido.** Sugestão tem borda tracejada, rótulo “Sugestão — revise” e nunca número de pedido.
3. **Pagamento e preparo são eixos separados.** Badge de pagamento + etapa de produção, sempre com texto e ícone (nunca só cor).
4. **Linguagem do turno.** “Pix recebido”, “Aguardando Pix”, “Saiu para entrega” — sem jargão de banco de dados.
5. **Ação visível para cada alerta.** Todo aviso de saúde/sessão tem um botão que resolve ou explica o próximo passo.
6. **Legibilidade primeiro.** KDS com fonte grande, alto contraste, poucos elementos e cronômetro evidente.
7. **Acessível por padrão.** Alvos ≥ 44 px, foco visível, `aria-live` para novos pedidos, contraste AA, cor + ícone + texto.

## 4. Mudanças por área

### 4.1 Shell global e status do turno

- Faixa compacta no topo (ou card no Status) com três luzes:
  - **WhatsApp**: `Ativa` / `Precisa de QR` / `Console offline`;
  - **Console**: `No ar` / `Precisa de atenção`;
  - **Caixa**: `Sem pendências` / `N Pix a confirmar`.
- Cada luz tem um botão de ação: `Gerar QR`, `Verificar`, `Abrir caixa`.
- Alternância rápida **Claro/Escuro** no topo (sol/lua), mantendo a galeria de temas em Configurações.
- “Ajuda” com `Rever tour` e atalho para a demonstração.

### 4.2 Pedidos e distinção rascunho × ativo

Dois formatos visuais distintos:

| Tipo | Aparência | Rótulo | Ação primária |
|---|---|---|---|
| Sugestão/rascunho | borda tracejada, fundo suave, sem número | “Sugestão — revise e envie” / “Rascunho” | “Revisar e criar pedido” |
| Pedido ativo | cartão sólido, número `#123`, linha do tempo | etapa atual + pagamento | próxima etapa |

- Renomear o mapa de status para eliminar ambiguidade:
  - `paid_confirmed` → **“Pago — iniciar preparo”** (não “Novo”);
  - `dispatched` → **“Enviado à cozinha”**;
  - `draft` → “Rascunho”; `quoted` → “Orçamento”;
  - `awaiting_payment` → “Aguardando pagamento”.
- Tabela de Pedidos ganha coluna **Pagamento** (badge) além de **Etapa**; filtros “A receber” e “Fatura” explicam a regra em linguagem simples.
- Linha do tempo do pedido mostra ator (humano/integração) e horário; nunca só a cor.

### 4.3 WhatsApp assistido

- Bloco de sugestão com cabeçalho **“Sugestão — revise antes de enviar”**, cor âmbar, ícone de lápis e botão “Copiar/Preparar” (não “Enviar”).
- Pedido detectado na conversa entra como **“Rascunho de pedido”** (tracejado), com “Criar pedido” e “Descartar”; nada vai à cozinha antes de confirmar.
- Caixa de saída separada por tema, com estados claros: “Não respondida”, “No campo”, “Enviada”.
- Card **Sessão do WhatsApp** (spec própria): status amigável + QR + ação; sem termos como BiDi/WebSocket na interface.
- Quando desconectado: aviso no topo e na conversa (“WhatsApp precisa de reconexão — Gerar QR”), sem bloquear a leitura já carregada.

### 4.4 KDS / cozinha

- Colunas mantidas: **Novos → Em preparo → Prontos → Em entrega**, com cabeçalho grande e contador.
- Ticket enxuto:
  - `#número` e **cronômetro grande** (min);
  - itens com **quantidade + nome + observação em destaque**;
  - cliente só o primeiro nome (opcional); endereço apenas na coluna de entrega;
  - **sem total/preço** e sem tempos por item no caso normal;
  - atraso: borda vermelha + ícone + “Atrasado há X min” (cor + texto);
  - uma ação primária (“Iniciar preparo”, “Marcar pronto”, “Despachar”, “Entregue”); “Ver” como secundária.
- Modo cozinha: alto contraste, fonte maior, tela cheia, som e alerta de atraso; filtro por estação (se configurada).
- Alvos de toque ≥ 48 px; nada de ações destrutivas no cartão.

### 4.5 Pix e caixa

- Badges de pagamento com texto + ícone:
  - “Aguardando Pix” (âmbar, relógio);
  - “Pagar na entrega” (âmbar, dinheiro);
  - “Pix recebido (manual)” (verde, pessoa/check) com ator e horário;
  - “Pix confirmado (Mercado Pago)” (verde, ícone de integração);
  - “Estornado” (vermelho).
- Caixa “A receber” com uma ação primária **“Confirmar recebimento”** + diálogo mostrando valor/método; confirmação via integração é somente leitura.
- A cozinha **não** mostra pedido com pagamento pendente; se aparecer, é erro de estado e a UI sinaliza.
- Remover cores hardcoded de pagamento; usar tokens semânticos.

### 4.6 Status e saúde local

- Status deixa de ser só KPI: vira lista **“Precisa de atenção”** com ação:
  - “WhatsApp desconectado” → `Gerar QR`;
  - “Sem backup recente” → `Fazer backup agora`;
  - “Cardápio vazio” → `Importar cardápio`;
  - “Impressora sem resposta” → `Testar impressão`.
- Saúde técnica (banco, disco, logs) em detalhe expansível, com texto simples; nada de stack trace na primeira dobra.

### 4.7 Demonstração e primeiro passo guiado

- **Tour de primeiro uso** (4–5 passos) com um pedido de demonstração:
  1. conversa com sugestão;
  2. revisar e criar pedido;
  3. pagamento (Pix manual ou Mercado Pago);
  4. cozinha (iniciar/ficar pronto);
  5. entrega e pós-venda.
- Botões “Avançar”, “Pular”, “Rever depois”; progresso persistido (`onboarding_done`).
- **Modo demonstração** (`?demo=1`): faixa fixa “Demonstração — dados fictícios”, botão “Sair da demonstração”; sem envio real.
- Seed de demonstração cria um pedido em cada etapa para o tour nunca ficar vazio.
- “Rever tour” em Configurações → Geral e no menu Ajuda.

### 4.8 Temas e acessibilidade

- Tokens semânticos únicos para `ok`, `warn`, `bad`, `info`, `muted`, com variações claro/escuro.
- Alternância rápida Claro (papel) / Escuro (grafite) no topo; a galeria de 6 temas continua em Configurações.
- KDS com variante de alto contraste independente do tema escolhido.
- Contraste AA (texto normal ≥ 4,5:1; grande ≥ 3:1); estados sempre com ícone + texto.
- Foco visível, navegação por teclado, `aria-live` para novo pedido/alerta, respeito a `prefers-reduced-motion`.
- Revisar todos os `#hex` de status/pagamento no CSS e no JS; nenhum estado depende só de cor.

### 4.9 Ergonomia e responsividade

- Alvos de toque ≥ 44×44 px; espaçamento 8/12/16/24; botões primários com largura confortável.
- Layouts com `minmax(0,1fr)` e `min-width:0`; nada de altura fixa em cards; scroll apenas em listas.
- Breakpoints: 1440/1280/1024/768/480 e **1920×1080** para o monitor de cozinha.
- Validação por medição (mesmo método da exportação): 0 sobreposições e 0 overflow nas resoluções.
- KDS em tela cheia sem barras desnecessárias; botões grandes; nada de hover como única indicação.

## 5. Componentes e especificação visual

### 5.1 Badges de etapa (texto + ícone + cor)

| Etapa | Texto | Ícone | Tom |
|---|---|---|---|
| Rascunho | Rascunho | lápis | neutro tracejado |
| Orçamento | Orçamento | documento | info |
| Aguardando pagamento | Aguardando pagamento | relógio | warn |
| Pago, na fila | Pago — iniciar preparo | check | ok |
| Em preparo | Em preparo | fogão | warn |
| Pronto | Pronto | campainha | ok |
| Em entrega | Saiu para entrega | moto | info |
| Entregue/Retirado | Entregue / Retirado | check | muted |
| Cancelado/Estornado | Cancelado / Estornado | x | bad |

### 5.2 Badges de pagamento

| Estado | Texto | Ícone | Regra |
|---|---|---|---|
| pending + pix | Aguardando Pix | relógio | não vai ao KDS |
| pending + dinheiro/cartão | Pagar na entrega | dinheiro | só KDS após confirmação |
| confirmed manual | Pix recebido (manual) | pessoa | mostra ator/hora |
| confirmed MP | Pix confirmado (Mercado Pago) | integração | somente leitura |
| refunded | Estornado | seta | caixa |

### 5.3 Anatomia do ticket KDS

```
┌──────────────────────────────┐
│ #123            12 min  ⏱   │
│ 2× Frango à parmegiana       │
│    ⚠ sem cebola              │
│ 1× Arroz                     │
│ [ Iniciar preparo ]   Ver    │
└──────────────────────────────┘
```

- Fonte do número/cronômetro: 22–28 px; itens: 16–18 px; observação: 15 px em negrito.
- Atraso: borda 3 px vermelha + faixa “Atrasado há X min”.
- Sem preço, sem telefone, sem endereço fora da entrega.

## 6. Entregável de implementação (quando aprovado)

1. **Tokens e badges**: `web/styles.css` (variáveis semânticas, claro/escuro, alto contraste do KDS) e mapas `STATUS`/`PAYMENT` em `web/app.js`.
2. **Pedidos/Transações**: coluna de pagamento, cartão de rascunho tracejado, linha do tempo, ação primária única.
3. **WhatsApp**: bloco de sugestão explícito, rascunho de pedido, card de sessão (spec própria).
4. **KDS**: ticket enxuto, tipografia maior, atraso com ícone/texto, modo cozinha e tela cheia.
5. **Pix/caixa**: badges e confirmação manual com diálogo; integração somente leitura.
6. **Status/saúde**: lista “Precisa de atenção” com ações.
7. **Onboarding/demo**: tour de 5 passos, faixa de demonstração, seed por etapa, `onboarding_done`.
8. **Temas**: alternância rápida claro/escuro, auditoria de contraste e remoção de cores hardcoded.
9. **Responsividade/acessibilidade**: medição em 1440/1280/1024/768/480 e 1920×1080; foco, `aria-live`, alvos ≥ 44 px.
10. **Testes**: unitários de rótulos/badges e medições de layout; roteiro de turno simulado.

## 7. Testes e aceite

### Funcionais

- [ ] Sugestão não vira pedido sem “Revisar e criar pedido”.
- [ ] `paid_confirmed` não aparece como “Novo”; KDS mostra “Pago — iniciar preparo”.
- [ ] Pagamento pendente não entra no KDS; confirmação manual move para a fila.
- [ ] Badge de pagamento mostra origem (manual/MP) e ator/hora.
- [ ] Rascunho, pedido ativo e pedido pago são distinguíveis sem ler o texto miúdo.
- [ ] Tour conclui o fluxo inteiro em uma demonstração; “Pular” e “Rever” funcionam.
- [ ] Sessão do WhatsApp tem status e QR (spec própria) e a UI explica sem jargão.

### Visuais / responsivos

- [ ] 0 sobreposições e 0 overflow em 1440, 1280, 1024, 768 e 480 px.
- [ ] KDS legível a ~2 m em 1920×1080 (teste com operador).
- [ ] Tema claro e escuro com contraste AA; estados com ícone + texto.
- [ ] Alvos de toque ≥ 44 px; foco visível; `prefers-reduced-motion` respeitado.

### Roteiro de teste em turno simulado (usuário leigo)

1. Abrir o console pela primeira vez e seguir o tour até o fim (sem ajuda).
2. Receber uma conversa de teste, revisar a sugestão e criar o pedido.
3. Confirmar o Pix manual e ver o pedido entrar no KDS.
4. Na cozinha, iniciar preparo, marcar pronto e despachar.
5. Marcar entregue e conferir o pós-venda.
6. Simular WhatsApp desconectado, gerar QR e reconectar.
7. Alternar claro/escuro e usar o KDS em tela cheia.
8. Pedir ao usuário para explicar, em voz alta, a diferença entre “sugestão”, “pedido pago” e “pedido em preparo”.

**Aceite do teste:** o usuário conclui as 8 tarefas sem suporte, sem confundir pagamento com preparo e sem perguntar “isso é um pedido de verdade?”.

## 8. Riscos e decisões

| Risco | Mitigação |
|---|---|
| Excesso de mudanças visuais de uma vez | implementar em fases; manter atalhos e telas existentes |
| KDS com fonte grande quebrar em telas pequenas | layout próprio do modo cozinha; testar 1920×1080 e 1024×768 |
| Tokens de tema inconsistentes | auditoria de contraste e remoção de hex de status |
| Tour atrapalhar quem já usa | “Pular” + `onboarding_done` + “Rever tour” |
| Sugestão continuar ambígua | dois componentes distintos (tracejado vs sólido) e rótulos diferentes |
| Sessão do WhatsApp sem backend | implementar junto com `docs/spec/whatsapp-sessao.md` |

## 9. Fora de escopo

- Envio automático de WhatsApp sem revisão humana.
- Redesenho do site/landing.
- Mudança no modelo de dados de pedidos/pagamentos.
- Tradução para outros idiomas.
- Novo backend de impressão.
