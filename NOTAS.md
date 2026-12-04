# Notas de produto — melhorias futuras

Arquivo interno do repositório de código. **Não publicar na landing page.**

## Lançamento

- O repositório de código e o executável público serão publicados em **janeiro**.
- Até lá, o repositório permanece privado e o instalador não deve ser
  redistribuído; a landing mostra apenas o roteiro e a lista de espera.
- A landing pública e o roteiro `INSTALL_AGENT.md` já estão preparados.

## 1. Modo de atendimento heurístico sem LLM (futuro)

- O modo de atendimento **heurístico sem uso de LLM** entra em **features
  futuras**. Não anunciar na landing como disponível.
- O modo heurístico atual do console (regras + respostas prontas) é o que existe
  hoje; a evolução prometida é outra e deve ser tratada como roadmap.
- Quando entrar, precisa de: regras por intenção, fallback seguro, testes de
  conversa e um selo claro de “sem LLM” na interface.

## 2. Skill de interação com WhatsApp do “retrato CNPJ”

- Reaproveitar a habilidade de interação com WhatsApp usada no produto
  **retrato CNPJ** (rastreador social) para melhorar a mecânica do anota.aqui.
- Foco: leitura da conversa, triagem por intenção, composição de resposta e
  preenchimento assistido — mantendo a invariante de **não enviar** sem ação
  humana.
- Avaliar o contrato de leitura (DOM/BiDi), o tratamento de sessão/QR e o
  fallback quando o WhatsApp Web muda.
- Referência de implementação: skill de WhatsApp do retrato CNPJ no workspace do
  rastreador social; comparar com `python/anota_core` e o perfil dedicado do
  Firefox em `127.0.0.1:9222`.
