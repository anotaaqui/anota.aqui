# Documentação

Índice dos documentos do projeto.

## Produto e arquitetura

- [Arquitetura](architecture.md) — componentes, fronteiras e fluxos
- [Spec da caixa de saída](spec/outbox.md) — estados, guardas e cópia sem envio
- [Spec da cozinha](spec/kitchen.md) — roteamento, KDS e impressão
- [Spec da sessão do WhatsApp](spec/whatsapp-sessao.md) — detecção de sessão ativa e reconexão por QR (planejado)
- [Spec de UX/UI do turno](spec/ux-ui-turno.md) — sugestão × pedido, KDS, Pix, temas e primeiro uso (planejado)
- [Roadmap](roadmap.md) — fases e o que está fora do MVP

## Decisões (ADRs)

- [0001 — Invariante de não-envio](adr/0001-invariante-sem-envio.md)
- [0004 — SQLite, escritor único](adr/0004-sqlite-escritor-unico.md)
- [0005 — WhatsApp assistido](adr/0005-whatsapp-assistido.md)
- [0006 — Impressão RAW](adr/0006-impressao-raw.md)
- [0007 — Sem screenshot](adr/0007-sem-screenshot.md)
- [0008 — Nome anota.aqui](adr/0008-nome-anota-aqui.md)
- [0009 — Bun (substituído)](adr/0009-runtime-bun.md)
- [0010 — Binário único](adr/0010-binario-unico.md)
- [0011 — Runtime Python](adr/0011-runtime-python.md)
- [0012 — Política de pagamento](adr/0012-politica-pagamento.md)
- [0013 — Console local](adr/0013-console-local.md)
- [0014 — Leitura via BiDi](adr/0014-leitura-bidi.md)
- [0015 — Instalação pelo código](adr/0015-instalacao-pelo-codigo.md)

## Operação

- [Instalação](install.md) — clonar, rodar e o que é manual
- [Iniciar tudo](start.md) — atalho de uso diário (console + Firefox + WhatsApp)
- [Release](release.md) — binários, hash e checklist público
- [Repositório](repository.md) — estrutura, branches, CI e segredos
- [Como contribuir](../CONTRIBUTING.md)
- [Segurança](../SECURITY.md)

## Colaboração

- [Threads abertas](../community/THREADS.md) — 9 tarefas para a comunidade e agentes.
- [Agentes](../community/AGENTES.md) — como colaborar com assistente.
- [Issues](https://github.com/anotaaqui/anotaaqui.github.io/issues) e
  [PRs](https://github.com/anotaaqui/anota.aqui/pulls).
