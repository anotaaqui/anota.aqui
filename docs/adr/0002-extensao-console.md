# ADR 0002 — Extensão como console e ponte

**Status:** aceito

## Contexto

O painel do operador (caixa de saída por tema, pedidos, KDS) precisa de clipboard, foco de aba e acesso ao DOM do WhatsApp Web. Um webapp servido pelo companion exigiria uma segunda ponte só para essas capacidades.

## Decisão

Uma única aba da extensão hospeda o console **e** faz o papel de ponte. O console é uma view da extensão; o KDS é a mesma aba em modo tela cheia.

## Consequências

- Permissões ficam em um único manifesto, auditável.
- O console funciona mesmo com o companion offline para leitura em cache (fase 2).
- Iteração de UI exige recarregar a extensão, não um dev server — custo aceitável no MVP.
- Um webapp separado pode ser adicionado depois sem quebrar o contrato, porque a lógica vive no core.
