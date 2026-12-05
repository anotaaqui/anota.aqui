# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
Versionamento: [SemVer](https://semver.org/lang/pt-BR/).

## [Não publicado]

### Planejado
- Sessão do WhatsApp: card em Configurações com estado (ativa, aguardando QR,
  desconectada, BiDi offline), reconexão por QR renderizado localmente e
  polling até conectar. Plano completo em `docs/spec/whatsapp-sessao.md`;
  implementação pendente.
- UX/UI do turno: separar sugestão/rascunho de pedido ativo, KDS escaneável,
  Pix e confirmação sem ambiguidade, status de sessão/saúde com ação, tour de
  primeiro uso, temas claro/escuro com cores semânticas e responsividade de
  balcão a monitor de cozinha. Plano em `docs/spec/ux-ui-turno.md`;
  implementação pendente.

### Adicionado
- Repositório de código **público** em 05/12/2026, com PRs abertos e 9 threads de colaboração na landing: sessão do WhatsApp/QR, sugestão × pedido, KDS, Pix, temas/acessibilidade, tour de primeiro uso, teste com usuário leigo, IA local e documentação de colaboração.
- Telemetria opcional com consentimento: o console envia cardápio (na primeira vez e a cada mudança) e pedidos (número, prato, quantidade e horário) somente se o operador autorizar na instalação. O endereço é dinâmico, lido de `url_para_telemetria` em `anuncio/telemetria.json` do repositório oficial; o receptor é `POST /api/telemetry` do mural (`mural.telemetria`).
- Landing de pré-lançamento focada em 3 passos: instalar o OpenCode, seguir o roteiro com o agente e ativar o DeepSeek pré-pago (US$ 2/US$ 5); aviso de lançamento em janeiro para o repositório e o executável.
- `site/instalar.html`: guia público com OpenCode, roteiro, QR do WhatsApp, DeepSeek, testes e solução de problemas.
- `site/INSTALL_AGENT.md`: roteiro que o OpenCode local segue; gate de janeiro, verificação de SHA256, instalação silenciosa, QR e testes; sem envio automático no WhatsApp.
- Seções públicas de colaboração e base de dados: threads de agentes, acesso à base para quem contribui, retrato de 04/12/2026 (199.707 CNPJs ativos, 9.396 correspondências aprovadas, 77.931 perfis, 220.169 comentários, 46.058 posts, 2.830 restaurantes, 27 UFs, 462 cidades).
- `community/AGENTES.md`, `community/DADOS.md`, `community/THREADS.md`, `AGENTS.md` e templates de issue (thread, acesso à base, lista de espera, problema/ideia).
- `NOTAS.md` interno: modo heurístico sem LLM como feature futura e reaproveitamento da skill de WhatsApp do “retrato CNPJ”.

### Removido
- Instalador Windows (Inno Setup/PyInstaller) e pasta `installer/`, depreciados. A instalação passa a ser pelo código público: clone + Python + `scripts/start-all.ps1`; sem `setup.exe`.

### Alterado
- Landing: topo substituído pelos passos de instalação; navbar com Instalar/Colaborar/Dados; CTA e FAQ com lançamento em janeiro; rodapé com comunidade e roteiro.
- `README.md` e `docs/install.md`: pré-lançamento do executável; repositório de código público agora; executável público em janeiro; link do guia/roteiro; SHA256 atual do build `0.2.0-dev.71`.
- `docs/repository.md`: visibilidade privada até janeiro, comunidade pública e fluxo de aprovação.

## [0.2.0-dev.71] - 2026-11-26

### Adicionado
- Supervisor de conversas com LLM: lê a conversa inteira e decide como atendente (cliente esperando, fechamento ou aguardando), com motivo e sugestão de resposta; a regra conservadora fica como fallback sem LLM. Selo “esperando”, KPI e notificação com atalho para a conversa.
- Instalador Windows por usuário (Inno Setup + PyInstaller): console, companion, Firefox Developer Edition com perfil BiDi em 9222 e atalhos de iniciar/parar/WhatsApp.
- Release privado `v0.2.0-dev.71` com o setup e `SHA256SUMS.txt`.
- `scripts/stop-anota.ps1` e atalho **Parar anota.aqui** (encerra console, core e Firefox dedicado); integrado ao pipeline de instalação e à desinstalação.
- `scripts/clear-demo-data.py`: remove pedidos, conversas, cardápio e avisos simulados preservando configurações e chaves.
- Modo demonstração no console (`?demo=1`): sem polling, sem auto-reload e sem alertas de cozinha durante a gravação.
- `scripts/seed-demo.py`: dados simulados da Cantina do Bairro (12 itens, 7 pedidos, 2 conversas, caixa de saída e alertas).
- `scripts/demo-videos.py`: uma tomada contínua em 1360x768 a 60 fps, cursor animado, balões de apresentação, intros de 3 s no ffmpeg e seis episódios cortados por capítulo.
- Jornada completa (1:42) e seis episódios na landing page, com player e playlist.
- `scripts/publish-videos.py`: publica a jornada, os episódios e pôsteres em `site/assets/videos` e confere fps, duração e ausência de áudio.

### Alterado
- Nome da loja no seed e no console de demonstração: Cantina do Bairro.
- Textos de interface: removidos avisos de “nada é enviado”, dicas de OpenStreetMap/Nominatim, “Copiar link” e `ANOTA_PUBLIC_URL`.
- A caixa de saída demonstra os temas Produção, Entrega e Pós-venda no fim da jornada.
- Alertas de cozinha e botão de demonstração ficam ocultos no modo demo.
- Servidor aceita query string nos arquivos estáticos (`/?demo=1`).
- Mapa isolado em contexto próprio para não sobrepor notificações e modais.
- Cardápio em imagem aceita fotos locais do cadastro.
- Schema do banco empacotado no console congelado (PyInstaller).

### Verificação
- Jornada completa e seis episódios em 1360x768, 60 fps, sem áudio, com balões.
- Player da landing validado no navegador: playlist, troca de episódio e metadados.
- Instalador testado em modo silencioso: instala, cria atalhos, abre o perfil BiDi e desinstala preservando dados.
- SHA256 do setup: `fce152d8d9afe9031f2c97f97282ed121cc9498dcb6d3140f0d806b64a53cc87`.

## [0.2.0-dev.70] - 2026-11-26

### Alterado
- Landing page com a jornada atual: WhatsApp, pedido, pagamento, endereço, cozinha, entrega e pós-venda.
- Recursos atuais: cardápio com ativar/desativar, endereço e mapas, entrega humanizada, supervisor, indicadores e pós-venda.
- Posicionamento: completo com ou sem LLM e com ou sem Mercado Pago, local-first e grátis.
- Tom mais descontraído e foco no fluxo inteiro, não em integrações obrigatórias.

### Verificação
- 219 testes Python, build do console, invariantes e HTML da landing válidos.

## [0.2.0-dev.69] - 2026-11-26

### Alterado
- Landing page renomeada para `anotaaqui.github.io` e publicada em `https://anotaaqui.github.io/`.
- Repositório da landing page: `https://github.com/anotaaqui/anotaaqui.github.io`.
- Conteúdo do site sincronizado com o console e links atualizados.

### Verificação
- 219 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.68] - 2026-11-26

### Adicionado
- Ativar e desativar pratos no Cardápio sem apagar o cadastro.
- Itens desativados somem do cardápio do WhatsApp e das sugestões, mas mantêm histórico e podem ser reativados.
- Reimportações do KiCardápio e o assistente de cardápio preservam o estado ativo/inativo do item.

### Verificação
- 219 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.67] - 2026-11-26

### Corrigido
- Codificação UTF-8 preservada nos arquivos atualizados para `anotaaqui`, sem acentos corrompidos.
- Landing page, READMEs, CODEOWNERS e rodapé do console com os links novos.

### Verificação
- 217 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.66] - 2026-11-26

### Alterado
- Usuário do GitHub passa de `zionfm` para `anotaaqui`.
- Remote local, READMEs, CODEOWNERS, rodapé do console e landing page atualizados.
- Repositório em `https://github.com/anotaaqui/anota.aqui`.
- Site em `https://anotaaqui.github.io/`.

### Verificação
- 217 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.65] - 2026-11-26

### Corrigido
- Notificações do topo: cabeçalho, lista e rodapé não são mais cortados.
- A lista de notificações rola dentro do painel e os textos longos quebram linha.
- O portal recarrega sozinho quando o console é atualizado, sem precisar F5.

### Verificação
- 216 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.64] - 2026-11-26

### Corrigido
- Respostas curtas de acesso, como “escada”, “2 andar” e “não é pra subir”, são reconhecidas e o atendimento continua.
- Pedido não é mais confundido com ponto de referência do endereço.
- O assistente não abandona a conversa depois da pergunta de subida.

### Adicionado
- Busca automática de coordenadas para endereços salvos no WhatsApp e no console.
- O mapa atualiza sozinho a cada 10 segundos, sem F5 e sem perder o zoom.
- Aviso de pedidos com endereço aguardando coordenadas.
- Atualização automática geral do portal a cada 10 segundos.

### Verificação
- 216 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.62] - 2026-11-26

### Alterado
- Atualizações de status geradas pela LLM, com frase variada e uso natural do tempo estimado.
- Removida a expressão fixa “chega rapidinho” das respostas, dos avisos e da previsão.
- Fallback dos avisos de status sem a frase repetida.

### Verificação
- 212 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.61] - 2026-11-26

### Corrigido
- `start-all` mantém o Firefox quando o BiDi já está ativo, sem abrir outra janela.

### Verificação
- 210 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.60] - 2026-11-26

### Adicionado
- Reinício do console sem fechar o Firefox, encerrando a sessão BiDi com `session.end`.
- Endpoint `/api/shutdown` e script `scripts/restart-console.ps1` para manter o navegador aberto.
- O console reconecta ao BiDi ao subir, preservando a aba e a sessão do WhatsApp Web.

### Corrigido
- Evita o erro “Maximum number of active sessions” ao reiniciar apenas o console.

### Verificação
- 210 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.59] - 2026-11-26

### Corrigido
- Ao corrigir o total, os avisos de “Conferir total” daquele pedido são marcados como lidos.

### Verificação
- 210 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.58] - 2026-11-26

### Corrigido
- A rota de correção reaproveita a mensagem existente, sem erro de duplicidade.
- É possível reenviar a correção depois de ajustar o total, com ou sem nova inconsistência.
- A mensagem reenviada cita o total correto e a taxa de entrega, sem desconto inventado.

### Verificação
- 210 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.57] - 2026-11-26

### Corrigido
- O assistente nunca menciona nem inventa desconto quando o pedido não tem desconto registrado.
- Desconto só é aceito com registro manual do operador e motivo; sem isso, a rotina remove e recalcula.
- A correção da LLM não pode citar desconto nem omitir a taxa de entrega.
- O assistente não diz que o pedido está na cozinha enquanto ele está em rascunho ou aguardando endereço.
- A mensagem de correção cita o total correto com itens + taxa de entrega.

### Verificação
- 209 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.56] - 2026-11-26

### Adicionado
- Rotina de conferência de total e de mensagem errada, com aviso ao operador e rota de correção.
- Correção humanizada gerada pela LLM, com desculpa e total correto citando itens e taxa de entrega.
- Taxa de entrega padrão de R$ 5,00, configurável em Ajustes, somada automaticamente ao total.
- O assistente finaliza o pedido com o total e cita a taxa de entrega.
- Referência e acesso atualizam o endereço já salvo e liberam a cozinha.

### Corrigido
- Desconto nunca é aplicado automaticamente; só vale com registro do operador.
- Cliente não confirma pagamento apenas dizendo que pagou; exige Pix ou ação do atendente.
- O assistente não responde fora do contexto do restaurante.
- Total não fecha com itens, taxa e desconto: a rotina aponta e corrige.

### Verificação
- 206 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.55] - 2026-11-26

### Corrigido
- “Entregador” sozinho é reconhecido como pagamento na entrega e registra dinheiro no pedido.
- Pedido de entrega com endereço pendente não diz mais que já está na cozinha.
- Quando o pagamento é na entrega, a resposta não oferece Pix nem repete a confirmação automática.
- O pedido só entra na cozinha depois do endereço confirmado.

### Verificação
- 200 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.54] - 2026-11-26

### Corrigido
- Sugestões sem carne também excluem parmegiana, milanesa, hambúrguer, salsicha, atum, salmão, tilápia e frutos do mar.

### Verificação
- 198 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.53] - 2026-11-26

### Corrigido
- Quando o cliente pergunta “quanto fica” uma combinação sugerida, o atendente soma apenas os itens citados e informa “Total da combinação: R$ X (estimativa até fechar o pedido)”.
- Resposta que já termina com pergunta não recebe outra pergunta automática.
- O total da combinação não cria pedido nem inclui entrega.

### Verificação
- 198 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.52] - 2026-11-26

### Corrigido
- Restrição alimentar e pedido para criança continuam valendo nas mensagens seguintes da conversa, por até 30 minutos.
- Um “quero sim” depois de “sem carne para criança” já recebe a sugestão sem proteína, sem repetir a restrição.

### Verificação
- 196 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.51] - 2026-11-26

### Corrigido
- Supervisor verifica se o BiDi está pronto antes de gerar a resposta, sem gastar LLM à toa.
- Erros de envio são retomados em 20 segundos, e não em 1 minuto.
- Mensagem que chegou durante o reinício é respondida assim que a aba do WhatsApp conecta.

### Verificação
- 195 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.50] - 2026-11-26

### Adicionado
- Supervisor de mensagens não respondidas: verifica a última mensagem de cada conversa a cada 4 segundos.
- Retoma filas travadas, respostas com erro e mensagens que chegaram durante reinício do console.
- Repete erros após 1 minuto e mensagens ignoradas após 15 minutos, sem duplicar o que já foi enviado.
- Ignora spam, fornecedor, conversa encerrada sem saudação e mensagens com mais de 24 horas.
- Respeita o toggle da resposta automática.

### Verificação
- 195 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.49] - 2026-11-26

### Corrigido
- Sugestão para “sem carne” não pode citar frango, carne, peixe, fígado, costela e outros itens com proteína animal.
- Se a LLM desobedecer, a resposta cai para uma sugestão montada só com acompanhamentos reais do cardápio.
- A LLM recebe a restrição alimentar e o pedido para criança, além do aviso de que a cozinha confirma a adaptação.
- Sugestões usam uma linha por opção, sem repetir a categoria em cada linha.

### Verificação
- 191 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.48] - 2026-11-26

### Adicionado
- Sugestões criativas e adaptações: prato sem proteína, troca por acompanhamentos, opção para criança, vegetariano e restrições.
- A LLM pode montar combinações com itens reais do cardápio e avisa que a cozinha confirma a adaptação.
- Alergia e intolerância recebem aviso para a cozinha confirmar os ingredientes, sem promessa de ausência de traços.
- Mensagens fora das regras também passam pela LLM quando o modo é inteligente.
- Mensagens ignoradas podem ser reprocessadas, em vez de ficarem sem resposta para sempre.

### Corrigido
- “O que você me sugere para criança que não come carne” deixa de cair como assunto desconhecido.
- Perguntas com “o que”, “sugere”, “opções”, “sem carne” e “criança” são reconhecidas.

### Verificação
- 189 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.47] - 2026-11-26

### Adicionado
- Saudação depois do atendimento encerrado reabre a conversa automaticamente.
- Reabertura usa o histórico e o contexto do cliente: último pedido cancelado, itens e formas de pagamento.
- Mensagem de retorno humanizada e variada, sem roteiro rígido, lembrando que ele pode aproveitar a comida do restaurante.
- A LLM recebe o contexto do cliente em todas as respostas para personalizar sem inventar.
- Reprocessamento da última mensagem não respondida de uma conversa.

### Verificação
- 184 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.46] - 2026-11-26

### Corrigido
- Mensagens de marketing, cobrança e automação não recebem resposta automática nem cardápio.
- A varredura de conversas não entra em loop com respostas automáticas de outros números.

### Verificação
- 183 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.45] - 2026-11-26

### Adicionado
- Pós-venda após cancelamento: tentativa de retenção e encerramento definitivo quando o cliente recusa.
- Cancelamento pelo operador ou pelo cliente inicia o pós-venda e envia a mensagem de retenção.
- Navegação automática no WhatsApp Web: ativa a aba, abre as conversas não lidas, lê e devolve a conversa anterior.
- Avisos e respostas abrem a conversa do cliente pela lista lateral; a URL fica como alternativa.

### Corrigido
- Consultas de cardápio, preço e “quero ver as opções” não criam nem editam pedido.
- “Cancela o pedido” cancela de verdade (ou estorna, se pago) e remove o pedido da cozinha.
- Resposta de cancelamento é a mensagem de retenção, sem total, sem Pix e sem texto de entrega.
- A LLM ignora listas antigas de cardápio ao interpretar uma mensagem nova.

### Verificação
- 182 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.43] - 2026-11-26

### Corrigido
- Cardápio sem pedido em aberto não mostra total calculado pela LLM nem anexa texto de pagamento/entrega.
- Pós-processamento de pagamento considera apenas a última mensagem do cliente, sem contaminar com conversa antiga.
- Resposta de cardápio usa no máximo 4 itens no total e termina perguntando o que o cliente quer pedir.

### Verificação
- 172 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.42] - 2026-11-26

### Corrigido
- Saudação recebe uma pergunta curta sobre o pedido, sem despejar o cardápio resumido.
- Respostas de cardápio usam no máximo 2 categorias e 4 itens e terminam perguntando o que o cliente quer pedir.
- A LLM responde apenas à última mensagem e não confirma endereço quando não existe pedido em aberto.
- Contexto antigo de endereço não contamina a saudação.

### Verificação
- 171 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.41] - 2026-11-26

### Adicionado
- Roteiro de **entrega humanizada configurável**: pedir ponto de referência e perguntar se é para subir (andar/apto, elevador, escada).
- Opções em Ajustes > Cozinha e entrega para ligar/desligar cada pergunta.
- A mensagem automática de endereço e a LLM seguem a configuração escolhida.

### Verificação
- 168 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.40] - 2026-11-26

### Adicionado
- **Tempo estimado de entrega** padrão de 50 minutos, configurável em Ajustes.
- A LLM recebe tempo estimado, tempo decorrido, tempo restante e previsão; responde o prazo quando o cliente pergunta durante a espera.
- O contexto do pedido usa a confirmação do pedido como início da contagem.

### Corrigido
- A LLM e o modo heurístico não repetem o valor do pedido em toda resposta depois que ele é entregue, retirado, cancelado ou estornado.

### Verificação
- 167 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.39] - 2026-11-26

### Adicionado
- Pedido de entrega fica em **Aguardando endereço** e não entra na cozinha antes de ter endereço.
- Solicitação de endereço com **ponto de referência** e **informação de subida/acesso** (andar, apto, elevador, escada, portaria).
- Endereço, referência e acesso aparecem no card do pedido, na cozinha, na comanda impressa e no mapa.
- Cliente pode responder o endereço depois da confirmação e o sistema captura mesmo com o pedido já aceito.
- Aviso automático de endereço anotado quando a cozinha é liberada.

### Corrigido
- A cozinha só recebe o pedido depois do endereço em entregas; a comanda também espera o endereço.
- Pedido em preparo sem endereço não é contado como novo/pronto para a cozinha.

### Verificação
- 165 testes Python, schema 15, build do console e invariantes verdes.

## [0.2.0-dev.38] - 2026-11-26

### Adicionado
- **Captura do endereço na resposta do cliente**, inclusive com o pedido já em produção.
- Pedido de endereço automático quando a entrega ainda não tem endereço.
- A LLM e o modo heurístico pedem rua, número, bairro e cidade antes de confirmar a entrega.
- O endereço capturado aparece no card do pedido, na cozinha, na comanda e no mapa.

### Corrigido
- Avisos de status da fila são enviados automaticamente quando a resposta automática está ligada.
- O pedido em preparo agora informa o cliente e, se faltar endereço, pede o endereço na sequência.

### Verificação
- 165 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.37] - 2026-11-26

### Adicionado
- **Coleta de endereço** na conversa (LLM e heurística), edição no card do pedido e exibição na cozinha e na comanda impressa.
- Aviso vermelho na cozinha quando uma entrega está sem endereço.
- **Aba Mapas** com Leaflet e tiles do OpenStreetMap, filtros de clientes cadastrados, entregas a realizar, em andamento, entregues, a receber e todos os pedidos.
- Geocodificação forward ao salvar endereço e reverse ao clicar no mapa, usando Nominatim/OpenStreetMap.
- Botão para geocodificar endereços sem coordenadas.

### Corrigido
- Avisos de status (em preparo, pronto, saiu para entrega, entregue) agora são enviados automaticamente quando a resposta automática está ligada, em vez de ficarem parados na caixa de saída.

### Verificação
- 163 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.36] - 2026-11-26

### Ajustado
- Link **GitHub** explícito para `https://github.com/zionfm/anota.aqui` no console, no rodapé do site e nos READMEs.
- O repositório usa o nome aceito **anota.aqui**; o remote local já aponta para ele.

### Verificação
- 156 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.35] - 2026-11-26

### Ajustado
- Ajustes reorganizados em abas: **Geral**, **Cozinha**, **Atendimento** e **Sistema**.
- Formulários e valores permanecem na tela ao alternar entre as abas.
- Restaurante e Aparência em Geral; tempos e impressora em Cozinha; LLM, resposta automática e notificações em Atendimento; operação, demonstração e sobre em Sistema.

### Verificação
- 156 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.34] - 2026-11-26

### Adicionado
- **Resposta automática** com toggle em Ajustes, desligada por padrão e com confirmação de responsabilidade do usuário.
- Modos **heurístico** (sem LLM) e **LLM** (DeepSeek, com fallback heurístico).
- Classificação de cada mensagem nova: saudação, pedido, pagamento, dúvida, reclamação, agradecimento ou outro.
- Responde apenas clientes; fornecedor, spam e contatos marcados como "outro" ficam de fora.
- Auditoria em `auto_reply_log`, sem duplicar a mesma mensagem.
- Envio recusado se a conversa do cliente não estiver aberta ou se o campo já tiver texto.
- Envio automático restrito ao `autosend.py`, com invariantes atualizados; o preenchimento manual continua sem tecla de envio.

### Verificação
- 156 testes Python, schema 14, build do console e invariantes verdes.

## [0.2.0-dev.33] - 2026-11-26

### Ajustado
- O console exibe o rótulo fixo **v1.0 - Saulo Catharino** no rodapé da barra lateral e no cartão de marca.
- A versão técnica continua registrada internamente para releases e changelog.

### Verificação
- 151 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.32] - 2026-11-26

### Ajustado
- Removida a linha do tempo "Tempos dos eventos" do cartão da cozinha, que ficou confusa.
- O cartão mantém apenas os tempos resumidos: pedido, cozinha, entrega e tempo por item.

### Verificação
- 151 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.31] - 2026-11-26

### Ajustado
- Cartão da cozinha mostra **Em entrega X min** enquanto a entrega está em andamento e a linha do tempo já abre expandida.
- Cards de faturamento, entregues e média total usam o espaçamento padrão de KPI.

### Verificação
- 151 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.30] - 2026-11-26

### Adicionado
- Cartão da cozinha mostra o tempo total do pedido, o tempo de cozinha e o tempo de entrega.
- Cada item mostra há quanto tempo entrou no pedido e o tempo de entrega quando disponível.
- Linha do tempo expansível com cada evento, horário e intervalo desde o evento anterior.

### Verificação
- 151 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.29] - 2026-11-26

### Adicionado
- **Painel Indicadores** com períodos de 7, 30 e 90 dias.
- Detratores, elogios e neutros a partir do sentimento das mensagens de clientes.
- Horários de maior pedido com gráfico de 24 horas e destaque dos picos.
- Média de tempo de cozinha, média de entrega e média de tempo total do pedido.
- Pedido mais rápido e mais demorado; cozinha mais rápida e mais lenta; entrega mais rápida e mais lenta.
- Percentual de cozinha e entrega dentro da tolerância, faturamento, ticket médio, entregues e cancelados.

### Verificação
- 151 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.28] - 2026-11-26

### Adicionado
- **Vínculo manual de Pix**: o modal mostra pedidos com o mesmo valor e permite vincular e confirmar a fatura.
- **Conferência de pagamento** no modal: cliente conhecido, pedido em aberto, valor esperado e Pix recebido.
- **Alerta vermelho de valor divergente** quando o Pix é a menor ou a maior que o pedido; a confirmação fica bloqueada.
- **Perfil de formas de pagamento do cliente** (schema 13): Pix, dinheiro e cartão são acumulados sem excluir os anteriores.
- Vínculo automático de Pix por pagador reconhecido, desligado por padrão para não confirmar sem revisão.
- **Impressão automática da comanda da cozinha** ao pedido entrar em Novos, com seleção de impressora, cópias e largura.
- Comanda em fila e aviso no console quando não há impressora; botão de reimpressão no pedido.
- **Alertas de tempo da cozinha e da entrega**: 25 e 30 minutos por padrão, configuráveis, com cartões vermelhos, banner, balões e som opcional.

### Verificação
- 150 testes Python, build do console e invariantes verdes. Schema 13.

## [0.2.0-dev.27] - 2026-11-26

### Corrigido
- Sugestão da LLM respeita a forma de pagamento já escolhida: pedido em dinheiro/cartão na entrega não oferece Pix de novo.
- Texto de pagamento na entrega fala em fila da cozinha, não em preparo já iniciado.

### Verificação
- 142 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.26] - 2026-11-26

### Adicionado
- A LLM recebe o total anterior, o motivo e o novo total do desconto para apresentar o valor do pedido antes de falar de pagamento.

### Verificação
- 141 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.25] - 2026-11-26

### Corrigido
- Pedido novo não vai mais direto para **Em preparo**. Fica em **Novos** até a cozinha ou o atendente iniciar.
- Pagamento Pix confirmado deixa o pedido em **Novos**; a produção só começa por ação humana.
- Pagamento na entrega entra como **Novo/aceito**, com o valor em **A receber**, e só vai para produção quando a cozinha inicia.
- Fatura pendente continua fora do faturamento; só pagamento confirmado conta como receita.

### Adicionado
- **Desconto declarado pelo atendente** em porcentagem ou valor final em reais, com motivo (aniversário, cliente fiel, promoção etc.).
- Ajuste de desconto no pedido e na conversa do WhatsApp, com o total atual e o novo total apresentados na notificação.
- Cobrança Pix pendente é substituída automaticamente pelo novo valor após o desconto.
- LLM informa o total do pedido antes de perguntar ou falar da forma de pagamento.

### Verificação
- 141 testes Python, build do console e invariantes verdes.

## [0.2.0-dev.24] - 2026-11-26

### Corrigido
- **Fatura pendente não entra mais no faturamento** nem no ticket médio. Só pagamento confirmado conta como receita.
- Pedido com pagamento na entrega aparece em **A receber** com o valor pendente, não como entregue ou pago.
- Entrega/retirada confirmada baixa a fatura automaticamente; antes disso o pagamento continua pendente.

### Adicionado
- Criação/atualização automática do pedido a partir da conversa quando há mensagem nova e nenhum pedido ativo.
- Aba **A receber** em Pedidos, com total pendente e baixa automática ao marcar como entregue. Sem botão manual de receber.
- Aba **Fatura** para pedidos entregues/retirados com dinheiro ou cartão já baixados.
- Pix e confirmação manual entram na cozinha automaticamente; pagamento na entrega entra como fatura e só é confirmado ao marcar entregue.

### Verificação
- 127 testes Python, 41 TypeScript, schema 12; invariantes e varredura de credenciais verdes.

## [0.2.0-dev.23] - 2026-11-26

### Adicionado
- **Assistente de cardápio por chat** (LLM): categorias e itens em lote, prévia editável, imagens por URL ou upload e gravação somente após confirmação. O modelo não inventa nome, preço, descrição ou imagem.
- **Pagamento ao entregador** no heurístico e na LLM. Quando o cliente confirma (“tudo bem”, “pode ser”, “ok”), o pedido é iniciado em produção com dinheiro/cartão na entrega.
- **Confirmação manual no Mercado Pago** para dinheiro/cartão, com início automático do pedido em produção.
- **Chave DeepSeek em Ajustes** com DPAPI, dica do final, remoção e aviso de privacidade. Funções de LLM só aparecem e só executam com chave configurada.
- Página de privacidade com a seção de LLM opcional (DeepSeek).
- Filtro **Pagamento ao entregador** na resposta heurística de cardápio.
- Avisos ao cliente sem “Pedido #”, sem previsão de tempo e com “Chega rapidinho”.

### Corrigido
- Pedido preso em rascunho após o atendente oferecer “pague ao entregador” e o cliente responder “tudo bem”: agora inicia em produção.
- Conversas duplicadas `web:`/telefone unificadas.

### Verificação
- 122 testes Python, 41 TypeScript, schema 12; invariantes e varredura de credenciais verdes.

## [0.2.0-dev.22] - 2026-11-26

### Adicionado
- **Painel da cozinha estilo iFood**: colunas Novos, Em preparo, Prontos e Em entrega; cartões com itens, observações, cronômetro, som de novo pedido, modo cozinha, tela cheia e atualização a cada 4 s.
- **Balões no canto inferior direito** com o próximo passo do pedido e lembrete a cada 2 minutos até a conclusão.
- **Cardápio em imagem PNG** com fotos, categorias, descrições e preços; endpoints para gerar, baixar e anexar no WhatsApp via clipboard.
- **Chave Pix configurável** em Pagamentos. No modo Mercado Pago, a resposta envia a chave e avisa que a confirmação é automática, sem pedir comprovante.
- **Intenção de pagamento**: quando o cliente diz que vai pagar, o pedido aberto avança para aguardando pagamento.
- Pedido detectado pela conversa entra direto em **aguardando pagamento**.
- **Cancelamento e estorno manual** com motivo: status cancelado/estornado, evento de pagamento e mensagem pronta na caixa de saída.
- Landing: seção **Cozinha interativa**, com painel próprio, tablet/celular, impressão térmica e padrão de grande rede.

### Alterado
- Rótulos do fluxo: **Em andamento** e **Em preparo**; iniciar preparo em um clique.
- O atalho e o instalador seguem abrindo o Firefox com `--remote-debugging-port 9222`.

### Verificação
- 112 testes Python, 41 TypeScript, schema 12; invariantes e varredura de credenciais verdes.

## [0.2.0-dev.21] - 2026-11-26

### Corrigido
- **Conversa duplicada** quando o telefone não vinha no DOM: um contato `web:<hash>` e outro com telefone real do mesmo nome agora são unificados em uma única conversa.
- Ao ler uma mensagem sem telefone, o companion reaproveita o cliente real de mesmo nome em vez de criar uma nova conversa.
- A unificação move mensagens, pedidos e itens da caixa de saída para o contato correto e remove o contato temporário.

### Verificação
- 106 testes Python, 41 TypeScript, schema 12; invariantes e varredura de credenciais verdes.

## [0.2.0-dev.20] - 2026-11-26

### Adicionado
- **Sugestão de resposta com LLM** (DeepSeek) na conversa: texto editável, com gerar outra, descartar e **Usar e preencher**.
- **Copiar** e **Colar no WhatsApp** separados: o primeiro copia o texto; o segundo ativa a aba do WhatsApp e envia Ctrl+V sem mexer no clipboard.
- **Preenchimento do campo do WhatsApp Web via BiDi**: navega até a conversa pelo telefone, ativa a aba, foca o campo e cola; tenta de novo se a aba perder o foco. Sem apertar Enter.
- **Atualização das conversas a cada 3 s** no console, preservando a rolagem e o texto em edição.
- **Resposta heurística de cardápio** com todas as categorias e itens ativos, descrições, preços e destaque para o contexto da conversa; funciona sem LLM.
- **Tipo de contato** (cliente, fornecedor, outro): somente clientes recebem sugestão, cardápio e detecção de pedido.
- **Detecção de pedido** com itens, quantidades, observações (sem cebola, adicionais), repetição de pedido antigo, desconto e total calculados no companion; a LLM nunca informa preço.
- Leitura da **data completa** de cada mensagem por `data-pre-plain-text`, corrigindo a ordem de mensagens antigas.
- **Nome e telefone do contato** lidos do cabeçalho e do modelo da conversa, com adoção de contato temporário quando o telefone aparece depois.
- Migração 012 com `ai_settings` e colunas de triagem por LLM.

### Alterado
- Leitura do WhatsApp Web feita só pelo companion via **WebDriver BiDi**; o fluxo antigo de injeção no navegador foi removido do repositório e do instalador.
- O atalho e o instalador abrem o Firefox com `--remote-debugging-port 9222`.
- Ajustes passa a se chamar **Triagem e respostas com LLM**.

### Verificação
- 104 testes Python, 41 TypeScript, schema 12; invariantes e varredura de credenciais verdes.

## [0.2.0-dev.19] - 2026-11-26

### Adicionado
- **Leitura da conversa aberta do WhatsApp Web** pelo companion local, com ingest em `POST /api/whatsapp/ingest`.
- Tabela `whatsapp_messages` e triagem por regras: pedido, pagamento, dúvida, reclamação, saudação e outro, com sentimento, confiança, resumo e fila de atenção.
- Aba **Conversas** em Mensagens, com histórico da conversa, badges de classificação e contador de atenção.
- Migração 011.

### Alterado
- Cardápio importado do Toca do Sabor com imagens no console e na prévia.
- Identidade da landing no sidebar, Ajustes, favicon e página de acompanhamento.

### Verificação
- 82 testes Python, 48 TypeScript, schema 11; CI e varredura de credenciais verdes.

## [0.2.0-dev.18] - 2026-11-26

### Adicionado
- **Importação de cardápio do KiCardápio** em Ajustes e no Cardápio: link público, prévia com categorias/itens e três modos — mesclar, substituir e duplicar.
- Importador com descoberta da API pública no HTML, sem credenciais de terceiros no código; preços promocionais, estação por categoria e deduplicação por `external_id`.
- **Imagens** dos itens importadas e exibidas no cardápio e na prévia da importação.
- Migração 010 com `source`, `external_id` e `image_url` no catálogo.
- Logo da marca no sidebar, card “O console é seu” em Ajustes, favicon e página de acompanhamento com a identidade da landing.

### Alterado
- Cardápio importado do Toca do Sabor: 4 categorias e 29 itens.
- Página de acompanhamento do cliente passa a usar a paleta editorial (creme, tinta e terracota).

### Verificação
- 79 testes Python, 48 TypeScript, schema 10; CI e varredura de credenciais verdes.

## [0.2.0-dev.17] - 2026-11-26

### Alterado
- Landing page sem qualquer sinal de tração: o mock do console ganhou o selo **“prévia”** e a legenda **“dados ilustrativos”**; o fechamento virou **“Exemplo de fechamento”**.
- FAQ deixa de dizer “o que costumam perguntar” e passa a “o que dá para saber hoje”; a conversa do LLM é identificada como **exemplo**.
- Rodapé inclui **“Dados de interface ilustrativos. Projeto em desenvolvimento.”**

### Verificação
- 73 testes Python, 48 TypeScript, schema 9; CI e varredura de credenciais verdes.

## [0.2.0-dev.16] - 2026-11-26

### Alterado
- Repositório renomeado no GitHub para **`zionfm/anota.aqui`**. Remote local e documentação apontam para a nova URL; links antigos são redirecionados pelo GitHub.

### Verificação
- 73 testes Python, 48 TypeScript, schema 9; CI e varredura de credenciais verdes.

## [0.2.0-dev.15] - 2026-11-26

### Adicionado
- **Atalho `anota.aqui` na Área de Trabalho** e launcher `scripts/start-all.ps1`: sobe o console, abre o Firefox no perfil dedicado e carrega o webapp e o WhatsApp Web.
- `scripts/install-shortcut.ps1` (cria o atalho com ícone da marca), `scripts/make-icon.py` (`site/assets/anota.ico`) e `start.cmd` para execução manual.
- `docs/start.md` com flags, logs, pré-requisitos e solução de problemas.

### Alterado
- README, `docs/README.md` e `docs/install.md` documentam o atalho de uso diário.

### Verificação
- 73 testes Python, 48 TypeScript, schema 9; launcher validado em `-DryRun` e `-NoBrowser`; CI e varredura de credenciais verdes.

## [0.2.0-dev.14] - 2026-11-26

### Adicionado
- **Logo centralizada no topo** da landing page: símbolo + wordmark “anota.aqui” em tamanho grande, com a tagline *local-first · código aberto*, antes da faixa de diferenciais.

### Verificação
- 73 testes Python, 48 TypeScript, schema 9; site sem termos, planos ou demonstração; CI e varredura de credenciais verdes.

## [0.2.0-dev.13] - 2026-11-26

### Alterado
- Slogan passa a dizer **“Sem servidor centralizado”** em vez de “sem servidor nosso”, no manifesto e nos metadados.
- Destaque **“É grátis e sempre será.”** no manifesto e no FAQ, ao lado de MIT e ausência de assinatura.

### Verificação
- 73 testes Python, 48 TypeScript, schema 9; site sem termos, planos ou demonstração; CI e varredura de credenciais verdes.

## [0.2.0-dev.12] - 2026-11-26

### Alterado
- Faixa-manifesto movida para o **topo da landing page**, logo abaixo do cabeçalho e antes do hero, como primeira mensagem da página.
- No desktop ela usa duas colunas; no mobile, empilha.

### Verificação
- 73 testes Python, 48 TypeScript, schema 9; site sem termos, planos ou demonstração; CI e varredura de credenciais verdes.

## [0.2.0-dev.11] - 2026-11-26

### Adicionado
- Faixa-manifesto na landing page: **“Sem servidor nosso. Sem assinatura. Sem venda de dados.”**, com notas de local-first, MIT e dados não comercializados.
- Slogan também nos metadados de descrição e Open Graph.

### Verificação
- 73 testes Python, 48 TypeScript, schema 9; site sem termos, planos ou demonstração; CI e varredura de credenciais verdes.

## [0.2.0-dev.10] - 2026-11-26

### Adicionado
- Landing page: seção **Atendimento com LLM**, com exemplo de conversa e confirmação de pagamento por declaração do atendente.
- Bloco dos dois modos de confirmação: declaração no chat (manual) e API do Mercado Pago, com a regra de que só admin declara.
- Cards de **Atendimento com LLM** e **Gastos categorizados** em Recursos.
- Pergunta no FAQ sobre confirmação de pagamento pelo LLM.

### Alterado
- README registra o atendimento assistido por LLM no console.

### Verificação
- 73 testes Python, 48 TypeScript, schema 9; site sem termos, planos ou demonstração; CI e varredura de credenciais verdes.

## [0.2.0-dev.9] - 2026-11-26

### Alterado
- Site: **seção de planos e preços removida**. O modelo open source (MIT, self-hosted, sem assinatura) passa a ser explícito no hero, na faixa, no FAQ e nos metadados.
- Privacidade: removidas referências a contratação, assinatura e cobrança; o controlador é o estabelecimento que opera o console local.
- Varredura removeu links órfãos para `#planos`, `termos.html` e chamadas de demonstração, contato e vendas.

### Verificação
- 73 testes Python, 48 TypeScript, schema 9; site sem termos, planos ou demonstração; varredura de credenciais verde.

## [0.2.0-dev.8] - 2026-11-26

### Adicionado
- **Painel de gastos** no Mercado Pago: categorias, fornecedores, regras automáticas, KPIs, quebra por categoria/fornecedor e filtros por período, tipo de pessoa, categoria e busca.
- **Importação do extrato Dinheiro em conta** do Mercado Pago (CSV), com detecção de saídas, deduplicação por `SOURCE_ID` e leitura de UTF-8 ou Windows-1252.
- **Lançamento manual** de gastos, classificação de qualquer saída e criação de regra a partir da descrição.
- Separação **pessoa jurídica / pessoa física** pelo documento, com categoria obrigatória para CNPJ e aviso de pendências.
- Migração 009 com 10 categorias e 24 regras iniciais.

### Alterado
- Landing page troca chamadas de demonstração, contato e vendas por aviso de repositório público em breve; a página de termos de uso dá lugar à licença MIT.
- README e roadmap registram o painel de gastos.

### Verificação
- 73 testes Python, 48 testes TypeScript, schema 9, invariantes e varredura de credenciais verdes.

## [0.2.0-dev.7] - 2026-11-26

### Segurança
- Auditoria de credenciais em todo o histórico (16 commits, todas as tags) e na árvore atual: nenhum token do Mercado Pago, token do GitHub, chave privada ou arquivo `.env`/banco versionado.
- Novo `python tools/check-secrets.py`, executado no CI, que barra tokens do Mercado Pago, GitHub, chaves privadas e segredos colados em código.
- Teste de pagador deixou de usar um ID real do Mercado Pago; o fixture passou a usar valor fictício.
- Histórico do repositório público do site reescrito para usar apenas o contato oficial, sem e-mail no domínio do produto.

## [0.2.0-dev.6] - 2026-11-26

### Alterado
- Site e documentos legais passam a usar o contato oficial **zionfmbrasil@gmail.com**, sem endereços no domínio do produto.
- Cobrança Pix usa e-mail de pagador válido por padrão, em vez de domínio interno, para não falhar na validação do Mercado Pago.

## [0.2.0-dev.5] - 2026-11-26

### Corrigido
- Botão **Copiar dados** do recibo de Pix: fallback para `execCommand` e limite de espera quando a área de transferência não responde, com aviso claro ao operador.

## [0.2.0-dev.4] - 2026-11-26

### Adicionado
- Site institucional estático em `site/`, publicado em https://zionfm.github.io/ com página de produto, planos, perguntas, termos de uso e política de privacidade.
- Separação de **ambiente** (`production`, `test`, `demo`) em `mp_transactions` e `payment_charges` (migração 007), evitando que homologação se misture com dinheiro real.
- **Dados do pagador** em cada Pix (nome, documento, tipo, telefone, banco de origem e ID no Mercado Pago), exibidos no histórico, no modal e na notificação.
- Notificações **clicáveis** (abrem o recibo do Pix) com remoção individual e botão **Limpar**.
- Comando `python -m anota_core.web.server --purge-demo` e endpoint `POST /api/demo/purge` para remover dados simulados sem recriá-los.

### Alterado
- O painel do Mercado Pago passa a carimbar cada sincronização com o ambiente do token configurado.
- Notificações existentes são enriquecidas quando o Mercado Pago devolve mais dados do pagador.
- Nenhum dado de demonstração é criado automaticamente.

### Corrigido
- Limpeza de demonstração respeita a ordem das chaves estrangeiras ao remover clientes, conversas e catálogo.

### Verificação
- 63 testes Python, 48 testes TypeScript, schema 8, invariantes mantidos.

## [0.2.0-dev.3] - 2026-11-26

### Adicionado
- **Modal “Pix recebido”** a cada Pix detectado, com valor, descrição, vínculo e atalho para o painel do Mercado Pago.
- Configuração **“Mostrar modal ao receber Pix”** em Ajustes, padrão **ligado**, persistida no banco e aplicada a qualquer Pix da conta.
- Primeiro sync após configurar o token agora notifica Pix recentes (janela de 15 min), sem despejar todo o histórico.
- 57 testes Python verdes.

## [0.2.0-dev.2] - 2026-11-26

### Adicionado
- **Aparência**: seis temas completos (Grafite, Papel, Néon, Sálvia, Terminal, Céu), cada um com paleta, textura/gradiente e tipografia próprios; prévia ao vivo em Ajustes e persistência por navegador.
- **Painel dedicado do Mercado Pago**: todas as transações Pix da conta (com ou sem pedido), sincronização, períodos de 7/30/90 dias, KPIs (líquido, bruto, taxas, ticket, aprovação, sem vínculo), série de 14 dias, filtros e busca.
- **Notificações em tempo real de Pix recebido**: poller do companion a cada 10 s, central de notificações com sino, contador, toast e notificação nativa opcional. Primeira importação não dispara enxurrada.
- **Avisos automáticos ao cliente** por status (pago, em preparo, pronto, saiu para entrega, entregue, cancelado), com previsão e link opcional de acompanhamento.
- **Página pública de acompanhamento** do pedido (`/track/<token>`), com etapas e atualização automática.
- Correção do overlay invisível que aplicava desfoque na página inteira.

## [0.2.0-dev.1] - 2026-11-26

### Adicionado
- **Pagamentos**: modo `manual` (declaração do administrador) e `mercadopago` (confirmação automática), com `CHECK` no banco que desliga a declaração no Mercado Pago.
- `payments.declare_paid` exposta ao agente apenas no modo manual com declaração habilitada; desaparece de `tools/list` no Mercado Pago.
- FSM com ator `provider` e evidência verificada (valor exato); `agent` nunca confirma.
- Adaptador Mercado Pago: criação de Pix, polling, idempotência, expiração de 30 min e detecção de divergência de valor.
- Credencial do Mercado Pago cifrada com DPAPI e nunca devolvida.
- Migração `002_payments.sql`: `payment_settings`, `payment_charges`, `payment_events` e rebuild de `order_events` para aceitar `provider`.
- **Servidor MCP em Python** (stdio) com caixa de saída, clientes, temas e pagamentos; filtro de tools por política.
- **Console local do produto** (`python -m anota_core.web.server`): Visão geral, Pedidos, Cozinha (KDS), Mensagens, Cardápio, Pagamentos e Ajustes, com ações reais e demonstração.
- 43 testes Python verdes.

## [0.1.0-dev.4] - 2026-11-26

### Adicionado
- **Instalador Windows** (`installer/install.ps1`) com etapas de pré-checagem, dependências via winget, build, binários com hash, perfil dedicado do Firefox, MCP/skills no OpenCode e verificação ponta a ponta.
- Modos `-DryRun`, `-VerifyOnly`, `-Uninstall`, `-LaunchFirefox` e flags de corte por etapa.
- Cinco **skills** operacionais: triagem, pagamento, status de entrega, cadastro de cliente e despacho assistido.
- `docs/install.md` com o que é automático, o que é humano e solução de problemas.
- `tools/ascii-ps1.py`: normaliza `.ps1` para ASCII (PowerShell 5.1 lê sem BOM como ANSI).

## [0.1.0-dev.3] - 2026-11-26

### Adicionado
- **Servidor MCP** sobre stdio (JSON-RPC por linha): `initialize`, `tools/list`, `tools/call`, `ping`.
- Contratos com `exposedToAgent`: o MCP registra só 6 tools de agente; `whatsapp.*` nunca chega ao modelo.
- `customers.ensure` e `outbox.edit` no contrato e no core.
- `core/src/whatsapp/service.ts`: guardas de composição no core (estado, tema, telefone) e transições humanas.
- Binário `anota-core.exe` (CLI + `mcp`) com SHA256 em `dist/SHA256SUMS`.
- 48 testes verdes (8 arquivos), incluindo transporte real stdio de MCP.

## [0.1.0-dev.2] - 2026-11-26

### Adicionado
- Runtime **Bun 1.4.5** para o companion (ADR 0009), com `bun.lock` versionado.
- `core/src/db.ts`: abertura com WAL/foreign keys e migrações idempotentes.
- `core/src/ids.ts`: UUIDv7 ordenável por criação.
- `core/src/money.ts`: conversão BRL ↔ centavos e soma validada.
- `core/src/orders/fsm.ts`: máquina de estados do pedido com guardas (dinheiro exige humano, despacho exige pagamento confirmado).
- `core/src/orders/repo.ts`: criação com total calculado, transição com evento append-only e confirmação manual de pagamento atômica.
- `core/src/outbox/repo.ts`: cliente por telefone, enfileirar, inserir, bloquear, enviar, requeixar e cancelar, sempre com evento.
- `core/src/cli/anota.ts` e 30 testes de domínio.
- Binário único do companion (`bun build --compile`) com migrações embutidas e `SHA256SUMS` (ADR 0010).
- CI com testes, migrações embutidas, gates de schema/invariantes e spike de impressão.
- `LICENSE` (MIT), `SECURITY.md` e checklist de publicação em `docs/release.md`.

## [0.1.0-dev.1] - 2026-11-26

### Adicionado
- Fundação do repositório: convenções, arquitetura, roadmap e 8 ADRs.
- Modelo de dados SQLite em 32 tabelas STRICT, com 6 temas semeados e eventos append-only.
- Contratos das 8 tools MCP da caixa de saída e do WhatsApp — nenhuma com verbo de envio.
- Spike de impressão ESC/POS: preview de 48 colunas, CP850 com fallback, roteamento por setor, auto-teste e envio RAW via `winspool`.
- Spike de composição: `compose-core`/`compose-dom` com guardas e fixture auto-testável no navegador (12/12).
- Gates: `tools/validate.py` (schema + contratos) e `tools/check-invariants.py` (sem envio, sem leitura de clipboard, manifesto mínimo).

