# Importação de cardápio (KiCardápio)

O console importa o cardápio público de um restaurante do KiCardápio pelo link
(`https://kicardapio.com.br/<slug>`), com categorias, itens, descrições, preços e
imagens.

## Como funciona

1. O link é validado contra o host `kicardapio.com.br`.
2. A página é lida e o importador descobre a API pública do Supabase usada pelo
   próprio cardápio (URL do projeto e chave `sb_publishable_`), sem embutir
   credenciais de terceiros no código.
3. São buscados o estabelecimento, as categorias visíveis e os produtos
   disponíveis.
4. O usuário escolhe o modo e confirma.

## Modos

| Modo | Comportamento |
|---|---|
| **Mesclar** | Atualiza itens existentes e adiciona novos; mantém o restante. É o padrão. |
| **Substituir** | Apaga categorias e itens atuais e importa este cardápio. O histórico de pedidos é preservado (os itens viram snapshots sem vínculo). |
| **Duplicar** | Mantém o cardápio atual e cria uma cópia separada, com categorias sufixadas pelo nome do restaurante. |

Reimportar em **mesclar** é idempotente: o vínculo é feito por
`source='kicardapio'` + `external_id` (UUID do produto/categoria). Categorias e itens
vazios são ignorados.

## Imagens

As imagens são importadas do CDN do KiCardápio (`image_url`) e aparecem no cardápio
do console. Elas são carregadas com `loading="lazy"` e sem referrer. Nesta versão não
há cópia local das imagens; se o cardápio ficar offline, as fotos não carregam.

## Limitações

- Adicionais, opções e grupos de modificadores do KiCardápio não são importados.
- Os preços usam o promocional quando menor que o cheio.
- A importação depende da API pública do KiCardápio; se ela mudar, o importador
  precisa de ajuste.
- Não há sincronização agendada: a atualização é manual, pela mesma tela.
