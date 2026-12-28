# Postgres único por padrão

## Banco
- ✅ 46 · Um Postgres por padrão, dois como opção (compose: hub no servidor dos apps, reserva de conexões do hub, banco `hub` protegido em backups/restores)
- ✅ 47 · Limites por app no Postgres (statement_timeout, idle_in_transaction_session_timeout, temp_file_limit no provisionamento)
- ✅ 48 · Apps de exemplo com role própria, sem superusuário (senha por app, dono das tabelas também em volume existente, variáveis do cofre)

## Instalação
- ✅ 49 · --db-mode single|split e pergunta interativa (padrão single), resumo e consentimento, segredos novos completados num .prod.env existente (split removido na 53)

## Docs
- ✅ 50 · Guias, prod.env.example e CHANGELOG (inclui trocar de modo depois: dump e restore)

## Fechamento
- ✅ 51 · hub-check --all, instalação isolada nos dois modos, limpeza

## MVP: só um Postgres
- ✅ 52 · scripts/db-merge.sh: move o banco `hub` do servidor antigo para o único (dump/restore, conferência, contêiner antigo parado e renomeado para rollback)
- ✅ 53 · Compose só com um servidor; sem --db-mode, pergunta e variáveis do split; trava (install, hub-start, dev.sh, hub_update) quando há `<projeto>-db` antigo
- ✅ 54 · Docs, prod.env.example e CHANGELOG (atualização de quem tinha dois servidores)
- ✅ 55 · hub-check --all, fusão testada em instância isolada no formato antigo, limpeza

## Laboratório: sessão do usuário sem bus
- ✅ 56 · Reproduzir em laboratório RHEL o servidor sem bus do usuário e validar a correção da TI (restart de user@)
  - ✅ imagem Rocky 9 + usuário rootless com linger, "app vizinho" net=host iniciado fora da sessão
  - ✅ antes: bus removido, rede nomeada falha como no servidor, install.sh para com a orientação
  - ✅ "TI": systemctl restart user@<uid>.service; bus volta; vizinho sobrevive?
  - ✅ depois: install.sh padrão, /readyz, publicação de app novo sem comando no servidor, reboot
  - ✅ limpeza e registro em docs/task-details.md
- ✅ 57 · Laboratório: alternativas se a TI negar caminhos
  - ✅ S2: bus restaurado, units do usuário proibidas (só cron): --no-systemd --autostart cron, app novo, reboot (corrigido: hub-start.sh sem ~/.local/bin no PATH do cron)
  - ✅ S3: restart negado (sem bus, só cron): corrigido (systemd-run próprio do socket do hub, CONTAINER_HOST)
  - ✅ registro em docs, limpeza
- ✅ 58 · Laboratório: user@.service desativado pela TI (ExecStart=/bin/true, sem systemd --user)
  - ✅ servidor simulado com o mesmo user@.service do servidor real, vizinho pelo cron
  - ✅ install.sh padrão para com a orientação; --no-systemd --autostart cron verde (corrigido: install detecta o user@ desativado e segue sem systemd)
  - ✅ app novo publicado, rede nomeada, reboot
  - ✅ registro em docs, limpeza

## Implantação real: melhorias apontadas pelo agente implantador
- ✅ 59 · Correções da instalação em rede corporativa
  - ✅ bucket de exemplo: contêiner do mc sem o proxy herdado (post.sh, iso-instance.sh)
  - ✅ doctor: build de prova com cgroupfs no modo sem systemd
  - ✅ --ca-file grande (bundle do sistema) recusado com mensagem clara
  - ✅ reexecução: aviso quando opção diverge do .prod.env
  - ✅ doctor: espelho interno falhando pelo proxy sugere --no-proxy <host>
- ✅ 60 · Flags não interativas: login Microsoft (Entra) e proxy reverso na frente
  - ✅ --entra-tenant/--entra-client-id/--entra-client-secret-file/--entra-domains/--entra-role/--local-login
  - ✅ --trusted-proxy <CIDR>; doc do Nginx externo com TLS
  - ✅ docs, CHANGELOG, hub-check

## Implantação real: relatório de testes no browser (2026-11-18)
- ✅ 62 · Runtime em host sem delegação de cgroup: métricas "indisponível" (não o agregado do usuário), aviso de overcommit/CPU não aplicada, socket real no rótulo, imagens locais sem docker.io/
- ✅ 63 · Apps de demonstração: botões estáticos com aviso visível, lista recarrega após cadastrar, dados coerentes (totais e status por data), horário no fuso configurado
  - ✅ correções nos apps e no SDK (`hub_sdk.locale.zone()`) · subagente: Corrigir apps demo (tarefa 63)
  - ✅ cartão de ajuda, perfil de conformance do inventory (303) e E2E ajustados
- ✅ 64 · Consistência do hub: idioma padrão respeitado e traduções completas, disponibilidade "desde a instalação", Coletor na Saúde, instalação sem "restart pendente" nem variáveis de exemplo soltas, nome de exibição do app em todas as telas
- ✅ 66 · Deploy no Podman rootless: alias DNS do nome final no candidato, staging sem os aliases de produção, implantação só conclui se o hub alcança o app pelo nome (senão falha com a causa)
- ✅ 67 · Botão "i" (stack) dos cards de Aplicações só para admin
- ✅ 68 · App novo só em staging marcado "Unstable": sonda de produção só depois da primeira implantação em produção

## Refinamentos pedidos pelo dono (2026-11-18)
- ✅ 69 · Usuário SSO novo entra sem papel de admin (admin só por atribuição explícita)
- ✅ 70 · App oculto no catálogo: visível só para quem tem acesso ao app (config por app)
- ✅ 71 · Home sem a opção Inbox
- ✅ 72 · Home sem o contêiner de atalhos (shortcuts)
- ✅ 73 · Status: mensagem geral coerente com app instável
- ✅ 74 · Status: histórico de disponibilidade de um ano
- ✅ 75 · URL própria de staging: /staging/apps/<id>/… (x-hub-base com o prefixo; produção sem mudança)
- ✅ 76 · Selo "STAGING" no header global quando o ambiente for staging
- ✅ 77 · admin/runtime: cores distintas Plataforma/Aplicações, sem notas do engine e sem botões Docker/Podman
- ✅ 78 · Revisão de idioma: telas em inglês sem trechos em português (Copy prompt, JS e Python)
  - ✅ varredura das telas em inglês · subagente: Varredura de idioma misto
  - ✅ strings fixas em JS/Python: 51 pares novos no catálogo, 403 e paginador traduzidos no servidor
- ✅ 79 · Menu "⋯" das tabelas não fica cortado na última linha (abre para cima dentro do painel)
- ✅ 80 · Descrição da página num "i" que abre painel lateral (no lugar do subtítulo e das notas fixas)
- ✅ 81 · Versão do hub no header (só para quem está logado)
- ✅ 82 · Teste de adequação: app existente (FastAPI + Jinja) adequado ao hub sem perder layout, design e funções
  - ✅ app "legado" independente, com várias páginas, sidebar, formulários e JS próprio · subagente: Constrói app legado de frota
  - ✅ capturas de referência e roteiro funcional do app original (36/36)
  - ✅ outro subagente, sem contexto, adequa o app só com o prompt do Copy prompt · subagente: Adequa app Frota ao hub (rodada 1): 7/12 funções
  - ✅ avaliação conjunta: antes × depois (design, UX, funções)
  - ✅ melhorias: links profundos, PRG atualiza a URL, autosubmit, ícones e SVG próprio, help_card opcional, eixo do gráfico, roteiro de adequação, prompt, hub check (links e tema escuro), hub-check ressincroniza a CLI
  - ✅ rodada 2 com agente novo · subagente: Adequa app Frota ao hub (rodada 2): 33/36; achados: redirect de fragmento, confirmação com rótulo próprio, modal com formulário, nome na sidebar, menu do celular sem nome acessível
  - ✅ rodada 3 com agente novo · subagente: Adequa app Frota ao hub (rodada 3): 36/36, design e tema escuro coerentes
- ✅ 83 · Botão de SSO na tela de login com o rótulo "Microsoft SSO"

## Sessão, SSO e funções (2026-11-23)

- ✅ 84 · Sessão: 24 h sem uso, renovada enquanto o usuário navega (no máximo a cada 60 min), limite de 3 dias desde o login
- ✅ 85 · Contas do Entra ID sem "Redefinir senha" nem "Alterar senha"
- ✅ 86 · Funções padrão em 3 níveis: Administrador, Power User e User (antigo Colaborador)
- ✅ 87 · Inbox: seta do dropdown aparece como 2 triângulos; trocar por uma seta só
- ✅ 88 · /admin/users: faixa clara sob a coluna Ações no hover da linha (célula flex mais baixa que a linha)
- ✅ 89 · App de exemplo "Automações" (orquestrador): pacotes versionados (UI, API/CLI e MCP), processos com versão escolhida, gatilhos agendados e execuções; admin configura, usuário aciona e vê resultados; 3 pacotes de exemplo (CEP, feriados, CPF/CNPJ)
  - ✅ desenho a partir do módulo RPA de referência (modelo, parâmetros, agendamento, telas) · subagente: Extrair conceitos do módulo RPA
  - ✅ app em platform/demo-apps-py/automacoes (orquestrador: pacotes, processos, gatilhos, execuções em subprocesso sem segredos) · subagente: Construir app de exemplo Automações
  - ✅ integração na plataforma (compose, banco, registro, segredos, conformance, imagens, instalação)
  - ✅ correções vistas no app rodando: amostras fora do wheel, formulário do modal (405), polling após PRG do kit, checkbox esticado em .form-field
  - ✅ testes (app 75 + hub), conformance 25/25 (perfil com "roles"), E2E 35/35 e ui-sweep (2 achados de select vazio, corrigidos)
- ✅ 90 · Login depois de sair: "?next=/logout" levava a uma página "Method Not Allowed"
- ✅ 91 · Apps de exemplo com menos recursos por padrão (menos de 1 CPU)
- ✅ 92 · admin/runtime: remover a nota "App limits above the host capacity..."
- ✅ 93 · admin/runtime: "Capacidade do host" à esquerda e "Runtime" à direita
- ✅ 94 · Validar implantação: instalação nova e atualização de versão existente, medindo a indisponibilidade do hub e dos apps
- ✅ 95 · Riscos remanescentes da 0.3.0: atualização em servidor RHEL com Podman sem root, a partir da 0.2.0 com dois servidores de banco (db-merge + hub_update)
  - ✅ achado no laboratório Podman: hub_update.py, install.sh e db-merge.sh usavam `docker inspect` sem `--type container`; no Podman o nome `app-hub-db` casava com o volume `app-hub-db-data` e a atualização sem parada era recusada
- ✅ 96 · Rótulos de status no padrão das páginas de status (Statuspage): Operacional, Degradado (antes "Instável") e Indisponível / Outage
- ✅ 97 · admin/runtime: "Capacidade do host" mostra o uso real medido (/proc do host + uso de cada contêiner), atualiza a cada 5 s; "Aplicações" em magenta; hover com valor / total; runtime no "i" ao lado do título
- ✅ 98 · admin/runtime: "Atualizado às HH:MM:SS" no lugar de "Uso atual · atualiza sozinho"
- ✅ 99 · Ícones do menu: Status com o medidor (antes do grupo Operação); Operação com uma chave inglesa

## Apps de exemplo em inglês (0.4.0)

- ✅ 100 · ids e rotas dos apps de exemplo em inglês (inventory, suppliers, servicedesk, collector, automations), com migração automática das instalações existentes; telas seguem o idioma do usuário
  - ✅ inventário de tudo que guarda o id do app (hub, banco, segredos, contêineres, bucket, histórico) · subagente: Inventário de ids dos apps
  - ✅ desenho da migração (ordem, reversão, o que fica como histórico) - docs/task-details.md
  - ✅ renomeação dentro dos apps (pastas, pacotes, rotas, testes, conformance, E2E) · subagente: Renomear apps de exemplo para inglês (ativos virou inventory: `assets` colidia com /assets/ do hub)
  - ✅ renomeação na plataforma (hub, compose, registro, segredos, scripts, CI, docs, testes do hub)
  - ✅ migração automática (bancos, papéis, segredos, contêineres, bucket, dados do hub) - scripts/rename-sample-apps.sh + python -m hub.admin rename-apps; achados no teste real: valores do cofre presos ao nome (recifrar), redes antigas com a mesma faixa, valores da .prod.env, rotas no histórico
  - ✅ validação: atualização real 0.3.2 → 0.4.0 (dados preservados, ~1 min 40 s fora), conformance 5/5, E2E 52/52, ui-sweep 0 achados; hub-check --all

## Melhorias pós-0.4.0 (2026-11-24)

- ✅ 101 · admin/runtime: aviso "Runtime indisponível" com a causa provável em palavras simples (socket ausente, sem permissão, conexão recusada, tempo esgotado), não a exceção crua
- ✅ 102 · hub_update.py: depois da troca do hub, aplica o compose ao resto da pilha (apps, borda, bancos) sem recriar o hub; `--hub-only` mantém o comportamento antigo; builds sem atestação de proveniência (ids reproduzíveis: só o que mudou é recriado)
- ✅ 103 · Pacotes de exemplo (platform/samples/*.hubapp) regerados com os ids em inglês e 0,5 vCPU
- ✅ 104 · admin/runtime: x / y em CPU e memória (medição pelo /proc do contêiner quando o engine não mede), hover só com números, barras com escala e gráfico de área dos últimos 5 min em painéis separados
- ✅ 105 · MCP (OAuth) atrás de proxy corporativo: documento do cliente (Copilot desktop) falhava com "certificate verify failed" (IP fixado na URL do túnel); pelo proxy conecta pelo nome
- ✅ 106 · admin/deploys: sem a nota do manifest.json na importação; log de cada implantação guardado no registro (etapas, build, resultado; ações seguintes acrescentam) e exibido no painel lateral da versão no Histórico; aviso curto no lugar da mensagem longa
- ✅ 107 · Sem banners: admin/tasks não mostra mais "Sem resposta de" (motivo fica em /api/ops/tasks); runtime indisponível e avisos de Conexões viram linha discreta
- ✅ 108 · Cabeçalho do hub sem a caixa de pesquisa (confundida com a do app; Ctrl+K continua); guia dos agentes diz para onde vai cada item do cabeçalho próprio do app (pesquisa, notificações, menu do usuário, logo)
- ✅ 109 · Idioma padrão "Automático (idioma do navegador)": salvar outras configurações não fixa mais pt-BR

## Port de app existente: lacunas achadas com o Frota+ (2026-11-24)

- ✅ 110 · Hub: recolher a barra lateral do app no desktop; bloco da marca usa `AppInfo.color`
- ✅ 111 · SDK: ícone SVG sem `Markup` no código do app (sem S704); `sdk.search`/`sdk.outbox` no sdk.md
- ✅ 112 · CLI: `hub --version` com a versão do SDK; versão da CLI acompanha a do hub
- ✅ 113 · Guia e contrato: `@HUB@` sem hub, cores em tokens, outbox na mesma transação, destinatários de notificação e papéis no `hub dev`, caminhos do §29, POST → 303, nomes reservados, animações/SVG, flash
- ✅ 114 · Exemplo de referência: port do Frota+ (as is → to be) no guia

## Falhas E2E pré-existentes + 0.4.2 (2026-11-24)

- ✅ 115 · E2E (c)+(b) JS próprio: candidata do servicedesk presa em "migrações do banco em curso" - instância isolada não criava os papéis de banco dos apps (o hub implanta com o papel do app-env.json)
- ✅ 116 · E2E 07-staging: CSP da página de staging só liberava /_frag/<app>; agora /staging/_frag/<app>, ws e formulários de staging, scripts aprovados de staging
- ✅ 117 · E2E 06 backups: menu "⋯" de tabela com uma linha ficava cortado pelo painel (Restaurar escondido); sem espaço nos dois sentidos, abre como camada fixa. 0 B = suppliers sem banco e bucket vazio (esperado)
- ✅ 118 · E2E 15 storage: passa com `iso-instance.sh run` (variáveis da instância); sem defeito
- ✅ 119 · Release 0.4.2 (também: `hub` CLI sem o pacote da plataforma voltou a funcionar; rótulo "Connection string" com dica)

## Ajustes de UI + login único do CLI por OAuth (2026-11-25)

- ✅ 120 · admin/runtime: barras de CPU/memória deslizam até o valor novo (sem salto)
- ✅ 121 · Sem banners nas telas do hub (status, contêiner degradado, manutenção, aviso de versão, erro de login)
- ✅ 122 · admin/users: própria conta SSO mostra o ⋯ desabilitado com o motivo (menu vazio)
- ✅ 123 · Entra: papel padrão nunca é admin; conta do instalador assume o nome real da pessoa
- ✅ 124 · OAuth device flow (RFC 8628) + escopo `deploy`; sessão do CLI 30 dias sem uso / 90 dias total, refresh rotativo com detecção de reuso
- ✅ 125 · CLI: `hub login` pelo navegador (código de dispositivo), renovação automática, `hub mcp` e `hub deploy` usam o mesmo login; saída "não autenticado" orienta o agente
- ✅ 126 · Tokens só por usuário: remover admin/tokens e /api/admin/tokens; tokens de serviço migrados para quem os criou; "Revogar todos os acessos" em admin/users; usuário desativado perde todos os acessos
- ✅ 127 · Docs, instruções do MCP, CHANGELOG; E2E + ui-sweep; hub-check --all
- ✅ 128 · CLI atrás de proxy com inspeção TLS: confia no repositório do sistema e em SSL_CERT_FILE; certificado recusado explica o motivo (0.5.1)

## Acesso de leitura ao banco por host:porta (dashboards) (2026-11-25)

- ✅ 129 · Postgres na rede (opt-in): TLS obrigatório, faixas de IP só para contas de leitura, contas de serviço só pela rede interna; pg_hba e certificado geridos pelo hub
- ✅ 130 · Contas de leitura: admin cria com responsável, bancos escolhidos (produção/staging, nunca `hub`), validade no Postgres, só leitura e tempo máximo por consulta; nova senha, remover; param com a pessoa desativada ou com "Revogar todos os acessos"
- ✅ 131 · Tela "Acesso ao banco" (aba de Usuários) + API de administração
- ✅ 132 · Instalador interativo e flags (também numa instalação existente) + compose + docs
- ✅ 133 · Validação: conexão real com TLS de fora do contêiner, E2E, ui-sweep, hub-check --all

## Publicações mais rápidas (2026-11-25)

- ✅ 134 · Testes do hub em paralelo (pytest-xdist, até 4 processos)
- ✅ 135 · Check completo não roda de novo em código já verificado (assinatura do código; pre-push pula)

## Leitura do banco do hub (2026-11-26)

- ✅ 136 · Conta de leitura pode incluir o banco interno do hub (opção separada, explícita)
- ✅ 137 · Textos sem nome de ferramenta (clientes SQL, não DBeaver)
- ✅ 139 · Credenciais mostram os bancos liberados (nome para a conexão do cliente SQL)
- ✅ 138 · Validação: testes, ui-sweep, hub-check; mostrar o fluxo no browser

## Sem busca; tutorial (2026-11-26)

- ✅ 140 · Tutorial: tarefa "notificações" leva a /account#prefs (hoje cai na Inbox, sem formulário) e sai a tarefa "busca"
- ✅ 141 · Hub sem busca: /search, Ctrl+K, botão do cabeçalho, API/MCP search, estatísticas de busca, textos
- ✅ 142 · SDK e apps de exemplo sem `_hub/search`; contrato e docs
- ✅ 143 · Validação: hub-check --all, conformance, E2E, ui-sweep

## Textos enxutos (2026-11-26)

- ✅ 144 · "Acesso ao banco": sem a linha de status ligada, sem textos nos modais e sem a dica do banco do hub

## Bancos dos apps de exemplo com prefixo app_ (2026-11-26)

- ✅ 145 · Instalação nova: banco e papel `app_<id>` (job de papéis, init do banco, compose, variáveis semeadas, iso-instance)
- ✅ 146 · Instalação existente: renomeia `<id>` → `app_<id>` (banco, papel, grupo de leitura e contas de leitura) e reescreve as conexões guardadas
- ✅ 147 · Atualizador roda o job de papéis antes de recriar os apps
- ✅ 148 · Validação: migração real num Postgres com dados, hub-check --all, E2E, docs
- ✅ 149 · /admin/env: botão de filtro "Aplicação" e badges cortados na coluna Aplicação
- ✅ 150 · Catálogo (/applications) sem o estado "Operacional/Degradado" nos cards

## Variáveis e tarefas (2026-11-26)

- ✅ 151 · /admin/env: nome + cadeado ("Mantida pelo hub"); nome no app em cinza na linha de baixo; sem seta e sem "gerida"
- ✅ 152 · /admin/tasks (Tarefas): clicar numa tarefa abre o painel lateral com detalhes e log; coluna Tarefa com número sequencial no lugar do id
- ✅ 153 · Todas as tabelas paginadas com 10 itens por padrão; paginador com Anterior/Próxima no centro e "Itens por página" à direita

## UX: Governança, Backups e Observabilidade (2026-11-26)

- ✅ 156 · Governança (/admin): abas Geral · Aplicações · Segurança e chaves · Uso (proposta aprovada)
- ✅ 157 · Backups (/admin/backups): seções em abas, sem descrições desnecessárias
- ✅ 158 · Saúde › Observabilidade: filtros mais limpos

## Cabeçalho dentro do app e rodapé do menu (2026-11-26)

- ✅ 159 · Busca do app no cabeçalho (campo `search` do manifesto; o hub só abre a página do app)
- ✅ 160 · Sino dentro do app mostra só as notificações daquele app (+ "Ver todas")
- ✅ 161 · Ícone do GitHub e versão no rodapé do menu lateral
- ✅ 162 · Apps de exemplo, contrato e SDK; validação
- ✅ 163 · Relatório de integração: `--app-ink` deixa de ser sobrescrito pela cor do catálogo; opt-out do chevron do select; contrato explica papéis dos tokens e botões
  - ✅ relatório: `--app-ink`, opt-out do chevron, contrato
  - ✅ testes do Entra: `HUB_PUBLIC_URL` exportado vazava para o pytest
  - ✅ compatibilidade Tailwind/Bootstrap/HTML: rem 16px, select com especificidade zero, E2E 39
- ✅ 164 · Prova com app real de teste: subir original → validação do dono → adequação via "Copiar prompt" → comparação
  - ✅ réplica sintética descartada (substituída pelo app real de teste)
  - ✅ subir o app original e pausar para validação (validado pelo dono)
  - ✅ adequação ao hub pelo prompt da documentação (publicado no hub, porte parcial)
  - ✅ comparação lado a lado: porte reescreveu o CSS (363 KB → 12 KB), perdeu fontes/ícones e o layout
- ✅ 165 · Fidelidade visual na adequação de apps
  - ✅ 1 · fontes do próprio app (`@font-face` com URL do app) mantidas no CSS confinado
  - ✅ 2 · modo "marcação original": templates e CSS do app reaproveitados dentro do `workspace` (SDK + AGENTS.md)
  - ✅ 3 · `hub compare` (impressão de estilo: fontes, paleta, raios, contagens; porte ruim = 54–72%, limite 25%)
  - ✅ 4 · refazer o case de exemplo (subagente): visual fiel; só Tickets portado; compare 19,7–24,5%
  - ✅ 5 · ponte de tokens com especificidade zero (variáveis do app com nomes comuns)
- ✅ 166 · Fidelidade estrutural na adequação de apps
  - ✅ 1 · staging: login e redirect da barra final mantêm `/staging`
  - ✅ 2 · filtro por coluna (`data-hub-colfilter`) disponível para os apps
  - ✅ 3 · `hub compare` checa estrutura (colunas, campos, botões, imagens quebradas)
  - ✅ 4 · lote de validação (8 telas) + kit: dropdown, arrastar com fantasma, classe lembrada; correções de staging
  - ✅ 5 · adequação completa por novo subagente, só com o "Copiar prompt": 42min50s, incompleta (8 rotas, nenhuma passou no compare; RPA, Board e Admin como desvio)
- ✅ 167 · Adequação fiel já no primeiro ciclo
  - ✅ 1 · CSS original intocável (`assets/original/` + `hub-overrides.css`), conferido pelo `hub check`
  - ✅ 2 · inventário obrigatório (`port-inventory.md`), conferido pelo `hub check`
  - ✅ 3 · armadilhas conhecidas no AGENTS.md
  - ✅ 4 · receitas de conversão JS → hub (guia)
  - ✅ 5 · definição de pronto + modelo de relatório
  - ✅ 6 · ordem de trabalho (esqueleto + 1 tela, depois o resto)
  - ✅ 7 · `hub compare` por componente (estilo computado de cada elemento pareado)
  - ✅ 8 · bugs relatados: `{{ base }}/assets/files` 404, 303 com base pública, compare capturando o loader
  - ✅ 9 · vazamentos de CSS do hub no app (fonte `!important`, peso dos títulos → `data-hub-original`), achados pelo compare por componente
  - ✅ 10 · validação pesada (hub-check --all, E2E, ui-sweep) + release v0.13.0
- ✅ 168 · Remover aplicação (qualquer app; confirmação digitando o nome)
  - ✅ 1 · serviço: catálogo, containers prod/staging, backup opcional, banco/papel, auditoria
  - ✅ 2 · tela Operações › Aplicações: modal "digite o nome da aplicação"
  - ✅ 3 · API + MCP (destrutiva, confirm_token)
  - ✅ 4 · atalho "Remover apps de exemplo" (+ perfil demo-apps)
  - ✅ 5 · validação na 8093: app publicado removido pela tela (nada sobrou além da auditoria); modal corrigido para ficar acima do painel
- ✅ 169 · Ajustes de telas e texto
  - ✅ 1 · admin/runtime: ao abrir, já mostrar o desempenho dos últimos 5 minutos (não só a partir da entrada)
  - ✅ 2 · admin/tasks: tirar a coluna Tentativas da tabela (fica só no painel lateral do item); Duração no formato 20m3s (abaixo de 60s, só 57s)
  - ✅ 3 · revisão geral do app e da documentação: trocar travessão (-) por hífen simples (-)
- ✅ 170 · Desempenho da navegação: índices do Postgres e cache (HTTP, service worker, servidor)
  - ✅ 1 · auditoria (consultas sem índice, páginas lentas, cabeçalhos de cache, trabalho síncrono no loop)
  - ✅ 2 · leituras de auth/admin sem trava (escrita atômica); `ops.json` com snapshot por mtime nos caminhos quentes
  - ✅ 3 · `ops.json`: poda (25 por app/ambiente; nunca a ativa, pendentes ou alvos de rollback); versões da tela Aplicações memorizadas
  - ✅ 4 · catálogo i18n com ETag/cache; gzip dos assets; URLs versionadas (`?v=`) com cache de 1 ano
  - ✅ 5 · `tr`: pular textos maiores que o maior padrão + cache de resultados
  - ✅ 6 · loader do app: pular quando o app já foi aberto na sessão e o conteúdo chegou (aprovado pelo dono: opção a)
  - ✅ 7 · medido no mesmo ambiente: 100 usuários p95 414 → 331 ms, p50 75 → 43 ms; E2E, ui-sweep e conformidade ok
- ✅ 171 · Adequação completa sem atalhos
  - ✅ 1 · rota nunca é desvio (`[x]` ou `[h]` fornecida pelo hub); desvio "não portado" falha no `hub check`
  - ✅ 2 · `hub check` exige `hub compare` aprovado do código atual em cada rota `[x]` (`.hub/compare/results.json`)
  - ✅ 3 · `compare_ignore` no `port.json` para peças que o hub fornece (com motivo)
  - ✅ 4 · release v0.15.0 + CLI na instância isolada
  - ✅ 5 · subagente independente: ~3h10 de trabalho (sem as pausas por limite); app completo em staging (45 rotas, 41/47 compares ok); hub check vermelho só pelo seletor de tamanho da paginação (4 páginas)
- ✅ 172 · Correções do hub achadas na adequação v3
  - ✅ 1 · seletor "itens por página": o compare identifica o campo pelo rótulo (não pelo `name`); as 6 rotas passam
  - ✅ 2 · `data-hub-autosubmit`: 3 listeners → 1 (E2E: 4 requisições antes, 1 agora)
  - ✅ 3 · gateway repassa `X-Hub-Toast` (demais `x-hub-*` bloqueados); `hub.js` mostra o toast também na navegação
  - ✅ 4 · `data-hub-colfilter` mantém a paginação do `data-hub-table` (`HubKit.paginate`)
  - ✅ 5 · `hub deploy --env production` recusa adequação com a etapa porte vermelha
  - ✅ 6 · app v3: 47/47 compares ok no código atual, etapa porte verde; hub-check --all, ui-sweep e E2E ok; release v0.16.0
- ✅ 173 · Ajustes: remover aplicação sem senha; ações do painel de admin/runtime em menu
  - ✅ 1 · remover aplicação: sem pedir senha (usuários do Entra não têm senha no hub); confirmação só pelo nome
  - ✅ 2 · admin/runtime, painel lateral: botões ("Verificar banco", "Banco próprio de staging"…) num menu suspenso
- ✅ 174 · Remover o botão "Remover apps de exemplo" (tela, rota e textos)
- ✅ 175 · Desprovisionar armazenamento sem senha; "Remover" travado após o clique
  - ✅ 1 · desprovisionar: sem senha (o step-up saiu do hub); confirmação pelo bucket + force
  - ✅ 2 · remover aplicação: botão e campo travados durante a remoção; botão desabilitado com aparência de desabilitado
  - ✅ 3 · validar (hub-check, js-tests, E2E, ui-sweep 0 achados) e release v0.19.0
- ✅ 176 · hub_update.py: rotação dos backups de atualização (--keep, padrão 2)
- ✅ 177 · Correções do hub a partir do relatório de port de um app existente
  - ✅ 1 · D1: excluir opentelemetry-api 1.46.0 (quebra a telemetria do FastAPI) no hub-cli e no hub (o SDK fixa fastapi 0.141.1, sem otel)
  - ✅ 2 · D10: fonte do shell com !important não atinge botões/campos do #app-root
  - ✅ 3 · D11: app escolhe a sidebar recolhida por padrão (SDK + kit)
  - ✅ 4 · D8: hub compare --hub-selector; conteúdo do app quando o original é limitado
  - ✅ 5 · D9: hub dev diz quem ocupa a porta
  - ✅ 6 · Docs do guia (D2, D5, D6, D7, D9)
  - ✅ 7 · Validar (hub-check --all, E2E, ui-sweep) e release
- ✅ 178 · Sobras do relatório de port (ty no SDK, guia fora da rede, notas do guia)
  - ⛔ 1 · D17: avisos do ty em hub_sdk/outbox.py (não reproduz com ty 1.2.0; falta a mensagem exata do app)
  - ✅ 2 · D3: guia disponível sem web_fetch (hub mcp ou hub docs)
  - ✅ 3 · D14/D16: notas no guia de port
  - ✅ 4 · Validar e release
- ✅ 179 · E-mail via Graph para as aplicações (conta de serviço fixa)
  - ✅ 1 · conexão do tipo "mail" (tenant, client id, secret/certificado, caixa remetente); só uma; vínculo = app pode enviar
  - ✅ 2 · broker `POST /_hub/mail` (validação, limite por app, auditoria) + Graph `sendMail` + simulador
  - ✅ 3 · SDK `hub_sdk.mail.send` + guia
  - ✅ 4 · validar (hub-check --all, E2E, ui-sweep) e release
- ✅ 180 · Aprovações: motor com etapas (cascata) e paralelas, aprovadores por usuário/papel/e-mail
- ✅ 181 · Aprovações: página `/approvals/{id}`, lista por app (sidebar), Inbox e e-mail com link
- ✅ 182 · Aprovações: anexos (armazenamento do hub, só participantes)
- ✅ 183 · Aprovações: SDK, guia de port, validação e release
- ✅ 184 · Implantação via GitHub: repo de deploy + GitHub Environments aplicam o `.prod.env`
  - ✅ 1 · `deploy_env.py`: monta o `.prod.env` a partir do arquivo do repo + vars/secrets (protege senhas de infra)
  - ✅ 2 · `deploy.sh`: instala na 1ª vez, depois atualiza sem parada só quando algo mudou
  - ✅ 3 · template do repo de deploy (workflow, `hub-version`, `environments/`, CODEOWNERS)
  - ✅ 4 · docs (IMPLANTACAO.md), testes, teste real e release
- ✅ 185 · Validação pesada (v0.28.0, instância isolada)
  - ✅ 1 · subir instância isolada (`iso-instance.sh up`)
  - ✅ 2 · E2E completo (Playwright): 165 ok; 2 testes desatualizados corrigidos, axe instável (passou na repetição)
  - ✅ 3 · ui-sweep completo: 0 achados fora da allowlist (404 de aprovação para não participante = regra)
  - ✅ 4 · DR, zero downtime e chaos: bug de 502 no blue/green corrigido (rota por IP)
  - ✅ 5 · derrubar e limpar
- ✅ 186 · Testes reais: GitHub Actions (deploy-hub.yml) e 1º login SSO de aprovador só por e-mail
  - ✅ 1 · SSO: 1º login Entra cria a conta e liga a etapa por e-mail; aprovação em 2 etapas concluída
  - ✅ 2 · GitHub Actions: instalação, variável+secret sem parada, "nada mudou" e senha protegida recusada
  - ✅ 3 · limpar (app registration, repo, runner, instâncias)
  - ✅ 4 · bug: variável apagada continuava no container após Aplicar (rótulo hub.vars)
- ✅ 187 · Aprovações: item no menu da plataforma, link estável por id do app e e-mail personalizável pelo app
  - ✅ 1 · menu "Aprovações" (todos os papéis) com contador do que a pessoa decide agora
  - ✅ 2 · `/approvals/app/{app}/{id}` + SDK `approval_url()`
  - ✅ 3 · e-mail do pedido com modelo do app (assunto/HTML, marcadores), o hub mantém o link e os destinatários
  - ✅ 4 · testes, guia, ui-sweep, release
- ✅ 188 · SCL (controle de lacres) como app do hub a partir do UAT, só em dev (`hub dev`)
- ✅ 189 · `<select>` em `.form-field` com o texto cortado (CSS do shell) + teste E2E + guia de telas
- ✅ 190 · Aprovações: e-mail com o link estável; sem item no menu da plataforma
- ✅ 191 · SDK: sem o cartão "Precisa de ajuda?" na barra lateral dos apps
- ✅ 192 · Barra lateral dos apps: seções recolhíveis e páginas aninhadas (abaixo do item ou em menu flutuante)
  - ✅ 1 · SDK: `NavSection`, `NavItem(children, popup)`, template e testes
  - ✅ 2 · Shell: CSS (expandido, recolhido, celular) e JS (estado das seções, ativo no esqueleto)
  - ✅ 3 · Automações usa seções (admin), E2E, guia, CHANGELOG
  - ✅ 4 · hub-check --all, ui-sweep, release
- ✅ 193 · SCL (dev, fora do repo): cadastros próprios — usuários, grupos e permissões, status (rótulo e cor), filiais
- ✅ 194 · Barra lateral dos apps aprimorada: seção com ícone no modo recolhido, limite de itens com rolagem, rolagem com menus flutuantes, proteção contra marcação manual
  - ✅ 1 · SDK: `NavSection(icon, max_visible)`, `NavItem(max_visible)`, template e testes
  - ✅ 2 · Shell: menus flutuantes em posição fixa (barra rola), seção com ícone, cabeçalho do menu, limite de itens, proteção do modo recolhido
  - ✅ 3 · `hub check`: barra lateral fora da marcação do contrato reprova
  - ✅ 4 · Automações usa ícone/limite, E2E, guia, contrato, AGENTS do modelo, CHANGELOG
  - ✅ 5 · hub-check --all, ui-sweep, release
- ✅ 195 · Material Symbols completa servida pelo hub: nome inexistente vira marcador (nunca texto), `hub check`/`hub dev` apontam
  - ✅ 1 · Fonte do hub (3 estilos, eixo FILL, letras vazias, marcador) + script de geração + licença
  - ✅ 2 · Shell: `@font-face` + classes padrão; cópia do app da fonte é descartada (`hub-safe.js`)
  - ✅ 3 · `hub check` (§31) e aviso no terminal do `hub dev`
  - ✅ 4 · E2E 47, contrato §31, guia Telas, AGENTS do modelo, CHANGELOG
  - ✅ 5 · hub-check --all, ui-sweep, release (junto com 194)
- ✅ 196 · App aberto só com o próprio sidebar: menu de apps (9 pontos), nome do app no header, botão redondo de recolher no hub e nos apps
  - ✅ 1 · Sem rail do hub dentro do app; menu de apps respeita a visibilidade; "Gerenciar este app" (admin)
  - ✅ 2 · Botão redondo (hub e apps), 2 modos na barra do hub, Ctrl+B no app, sem piscar menus ao recolher
  - ✅ 3 · Barra do hub: menus em balão, opção única sem menu/dica
  - ✅ 4 · Testes (pytest, E2E 21/22), docs, CHANGELOG, hub-check --all, ui-sweep, conformance, release
- ✅ 197 · Doc de teclado (A11Y-TECLADO) atualizada para o menu de apps, botão de recolher e Ctrl+B
- ✅ 198 · Portal /developers: seções MCP e Parâmetros, guia de Aprovações
  - ✅ 1 · Seção MCP (/developers/mcp): conectar clientes, ferramentas, MCP local e do app
  - ✅ 2 · Guia de aprovações (/developers/guias/aprovacoes)
  - ✅ 3 · Seção Parâmetros (hub, SDK/apps, CLI) + teste que exige todo parâmetro lido no código documentado
  - ✅ 4 · Portal, testes, hub-check, ui-sweep, CHANGELOG, release
- ✅ 199 · Aprovações: HUB_APPROVALS_ALLOW_SELF=1 (desligado por padrão) deixa o solicitante decidir o próprio pedido
- ✅ 200 · Aplicar (reiniciar) por app × ambiente: alvo explícito, container mostrado, sem criar container, pendente por ambiente
- ✅ 201 · Menu de usuário: Abrir em staging / Voltar à produção (mesma página, só com permissão)
- ✅ 202 · Validação completa: E2E inteiro + ui-sweep (instância padrão) e E2E da liberação do solicitante (instância com a chave)
- ✅ 203 · CONTRATO-APP: tirar proteções que o hub não tem (ping WS, teto de buffer, hosts Graph)
- ✅ 204 · Inbox: limite por app e por destinatário (429), configurável
- ✅ 205 · WebSocket: inatividade conta tráfego nos dois sentidos (feed só de envio não cai)
- ✅ 206 · Modo de ambiente no menu de usuário ("Env: Produção|Staging"): filtra Aplicações, Início, Conexões e Variáveis
  - ✅ resolvedor de modo + "existe no ambiente" (cache) + app_href
  - ✅ /hub-env com permissão e destino; URLs fixas (sai redirect por cookie); links diretos de staging
  - ✅ menu de usuário "Env:", selo, sai a faixa
  - ✅ Aplicações/Início/9 pontos pelo modo
  - ✅ Conexões/Variáveis filtradas (pendências não; API não)
  - ✅ textos, docs, testes, E2E, ui-sweep, carga
- ✅ 207 · `hub docs`: índice, tópico, busca e cópia da doc do hub em uso (mesma fonte do /developers)
- ✅ 208 · Recibo do outbox (publicado/descartado + motivo) e do e-mail (`MailReceipt`)
- ✅ 209 · Status dos e-mails da aprovação (pendente aos aprovadores, conclusão ao solicitante) para o app

## Aprovações: prazo e modal (2026-12-16)
- ✅ 210 · Prazo da aprovação: o app informa um limite (`expires_at`); ao vencer, o hub marca `expired`, avisa o app e manda e-mail ao solicitante
- ✅ 211 · Pedido de aprovação como modal sobre a tela do app (`?hub-approval=<id>`, `hub-approval.js`); `open_in_app=True` faz o botão do e-mail abrir o app com o modal
- ✅ 212 · Actionable Messages (Outlook) opcional no e-mail da aprovação: cartão com refresh e decisão no próprio e-mail; padrão continua o e-mail HTML

## Erros silenciosos e carga (2026-12-16)
- ✅ 213 · hub-nav: um 503 do próprio app (ex.: pedido em 2 etapas sem broker) aparece na hora; só a página "indisponível" do gateway é repetida
- ✅ 214 · Página do pedido/Inbox: decisão recusada pelo hub (403 etc.) mostra a mensagem em vez de não fazer nada
- ✅ 215 · IMPLANTACAO.md: medição de carga de 16/12 (v0.38.0 × v0.39.x, mesma máquina)
- ✅ 216 · hub.js: página do app (GET) com 503 próprio mostra a mensagem; regra única em `Policy.retriable` (formulários também)
- ✅ 217 · Docs: regra do 503 no contrato; Entra com token v1 e escopo "Test Users" no guia de aprovações; cartão com etapas
- ✅ 218 · Validação pesada: E2E completo, DR (`py-dr.mjs`) e resiliência (`py-resilience.mjs`)
- ✅ 219 · Cartão do Outlook opcional por app: manifesto `approvals.outlook_card` (padrão `false`) + `HUB_AM_*` no hub; validação no deploy e no `hub check`; instruções no AGENTS.md

## Variáveis: painel lateral e filtros por coluna (2026-12-17)
- ✅ 220 · Variáveis: campo descrição (até 500), tipos Public/Secret/Connection string/Internal em todos os idiomas, internas só leitura (injetadas + mantidas pelo hub) com descrição pronta
- ✅ 221 · /admin/env: painel lateral (edição ao clicar, só leitura nas internas), sem coluna de ações nem busca separada, contador de aplicações com lista flutuante, coluna Descrição, ordem Variável/Tipo/Aplicação/Valor/Descrição, 25 por página
- ✅ 222 · Excluir variável pede confirmação
- ✅ 223 · Reinício pendente: só apps com container ativo; sem nenhum, o quadro some
- ✅ 224 · Menu lateral: grupos sem ícone
- ✅ 225 · Filtro por coluna (estilo planilha): cabeçalho clicável com contagem, efeito imediato, ordenar, buscar, selecionar todos; "Limpar filtros" acima da tabela, à direita; paginador no formato do servidor
- ✅ 226 · Demais telas: Tarefas e Variáveis usam o filtro na coluna; Uso, Auditoria e Observabilidade mantêm select (consulta paginada no servidor)
- ✅ 228 · Nome de variável: limite único de 80 caracteres (tela, API e MCP)
- ✅ 227 · Validação: hub-check, E2E, ui-sweep, release

## Pendências pós v0.40.0 (2026-12-17)
- ✅ 229 · Conformidade: espera aceita container sem healthcheck (instância isolada: 259 s → 51 s)
- ✅ 230 · iso-instance.sh down remove também as imagens app-hub-iso-*
- ✅ 231 · Implantações sem histórico: estado vazio na tela; E2E 29 tolera instância nova
- ✅ 232 · ui-sweep: nomes no filtro da coluna Variável na allowlist (0 achados abertos)

## Protótipo navegável da interface (2026-12-17)
- ✅ 233 · Captura de todas as telas do hub (instância isolada, dados demo) em HTML estático navegável, com fetch simulado
- ✅ 234 · Varredura de segredos na captura e publicação como artefato privado

## Ajustes de Variáveis pós-protótipo (2026-12-17)
- ✅ 235 · /admin/env: coluna Variável com largura fixa (280 px) e reticências; Descrição volta a ocupar o resto (regra antiga de 68 px removida)
- ✅ 236 · Página e item do menu passam a "App settings" em todos os idiomas
- ✅ 237 · Implantações passa a "Deployments" no título e no menu, em todos os idiomas
- ✅ 238 · Users and roles (Users, Roles, Database access), Tasks, Health, Logs and audit (Logs, Audit) em inglês em todos os idiomas: menu, título e abas
- ✅ 239 · Todas as telas do hub em inglês em qualquer idioma: grupos e itens do menu, título, eyebrow e abas (portal do desenvolvedor fora)
- ✅ 240 · Menu colapsado: grupos voltam a mostrar o ícone (alvo do hover que abre as opções); aberto segue sem ícone
- ✅ 241 · Abas internas das páginas em inglês em qualquer idioma (Settings, Health, Backups, Deployments, Containers)

## Ajustes do protótipo levados ao hub (2026-12-18)
- ✅ 242 · Menu do usuário: ambiente em dropdown; uma linha de largura total entre as seções
- ✅ 243 · Senha provisória (novo usuário, conta de leitura): Copiar e Gerar outra viram ícones ao lado do campo
- ✅ 244 · Applications: sem o "i" do card; clicar no card abre o painel lateral com as informações da aplicação

## Temas e ajustes do protótipo levados ao hub (2026-12-18)
- ✅ 245 · Identidade visual: subtítulo, logo, favicon, cor do header, cor da marca (paleta derivada), sidebar (cor, selecionado, ícone e cor do botão de recolher), fonte (lista + upload); theme.css gerado no servidor, também no portal do desenvolvedor e nas apps
  - Apps: tema do hub só como padrão; tokens próprios da app (--app-*) prevalecem
  - Azuis fixos (#3B55E6, #3048D0) trocados pelos tokens da marca
  - Campo de upload estilizado também em aba oculta
- ✅ 246 · Settings: aba Appearance como primeira aba (campos, prévia, bloco de código), "Language and region"; chaves de aba em inglês (?tab=…) em Settings, Backups e Health
- ✅ 247 · Header sem borda; sem eyebrow; título da página abre o painel de informações; "i" das seções sem círculo
- ✅ 248 · Tabelas: sem quebra de linha, reticências com tooltip, colunas ajustadas, sem rolagem horizontal
- ✅ 249 · Página Versions (Governance): histórico do CHANGELOG com categorias, hashes com link, versão instalada e disponível
- ✅ 251 · Portal do desenvolvedor em inglês em qualquer idioma (navegação, rótulos e páginas)
- ✅ 250 · Validação: hub-check, E2E, ui-sweep, release

## Git nos novos apps (2026-12-21)

- ✅ 252 · `hub project create` inicia repositório git com commit inicial; guia do agente sugere repositório remoto (nunca cria nem faz push)
- ✅ 253 · Portal do desenvolvedor: fundo da barra lateral personalizada respeitado no tema claro (regressão unitária + E2E)

## Sidebar dos apps com nomes longos (2026-12-22)

- ✅ 254 · SDK: `AppInfo(nav_width, nav_overflow)` (letreiro, popup ou quebra de linha) e ícone nos subitens; letreiro no hub vale também para apps já publicados
- ✅ 255 · Documentação: o guia dos agentes orienta a oferecer as opções ao desenvolvedor; referência do SDK, guia Telas, contrato §30 e AGENTS.md do projeto gerado

## Aparência do hub no `hub dev` (2026-12-23)

- ✅ 256 · Hub: rota pública de leitura da Appearance (`/assets/look.json`); CLI: `hub dev` copia o estilo do hub conectado, com última cópia sem rede e aviso de versão
- ✅ 257 · Documentação dos agentes, contrato e guias; validação ao vivo e release v0.44.0

## Auto-hide da sidebar (2026-12-23)

- ✅ 258 · Menu do hub e sidebar das apps: recolhida, expande pela borda esquerda ou direita, com realce esfumaçado na junção; sobre o ícone, só o nome
- ✅ 259 · SDK: `AppInfo(nav_reveal)` com `edge` (padrão, igual ao hub), `overlay`, `hidden` e `click`; documentação para agentes
- ✅ 260 · Validação (hub-check, E2E, ui-sweep) e release v0.45.0

## Página Connections (2026-12-23)

- ✅ 261 · Connections: tabela enxuta (Conexão, Descrição, Tipo, Vínculos, ⋯), painel lateral com detalhes, ações e teste; armazenamento do hub na mesma tabela e no menu "Nova conexão"
- ✅ 262 · Formulários: vínculos, links anônimos e operações em áreas com scroll e busca
- ✅ 263 · Documentação, validação (hub-check, E2E, ui-sweep) e release v0.46.0

## Guia de aprovações (2026-12-24)

- ✅ 264 · Guia: seção "Test in `hub dev`" e aviso sobre staging; release v0.46.1

## Atualização automática da CLI (2026-12-24)

- ✅ 265 · CLI acompanha a versão do hub conectado (instalação lado a lado, `hub update`, ligar/desligar)
- ✅ 266 · `hub dev` aberto se reinicia na versão nova em momento parado e volta se ela não subir
- ✅ 267 · SDK do projeto só com aceite (`hub update --sdk`), instrução no `AGENTS.md` e aviso no `hub check`
- ✅ 268 · Testes reais em Windows e Linux, documentação e release v0.47.0

## Inbox e aprovações (2026-12-28)

- ✅ 269 · Hub: lista enxuta em Inbox e Approvals, painel lateral para todo item (anexos, etapas, histórico, decisão), badge "Pendente"
- ✅ 270 · Aplicações: página própria de aprovações com o formato do hub (`Renderer.install_approvals`), painel sobre a tela no lugar do modal; página do hub continua como opção
- ✅ 271 · Service Desk com página própria; documentação para agentes, contrato e guias
- ✅ 272 · Validação (hub-check, E2E, ui-sweep) e release v0.48.0

## Correções da v0.48.1 (2026-12-28)

- ✅ 273 · Users: botões da coluna Ações centralizados e sob o título da coluna
- ✅ 274 · `hub pack` respeita o `.dockerignore`; diagnóstico do instalador no Git Bash; texto do aviso da Central de Serviços
- ✅ 275 · Validação e release v0.48.1
- ✅ 276 · Conferência do bug da página Users na versão implantada (concluída pelo dono)

## Ponto vermelho em Connections (2026-12-28)

- ✅ 277 · Connections: ponto vermelho ao lado da conexão cujo último teste falhou; release v0.49.0
