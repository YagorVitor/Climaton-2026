# ClimatonBrasil 2026 - backend

Backend da plataforma de apoio à gestão pública climática.

A implementação atual tem a fundação FastAPI/MongoDB e a ingestão da base climática, que é
interna, versionada e idempotente, com relatório de qualidade. Também há cadastro próprio de
gestor, autenticação, sessões revogáveis, RBAC, resolução da jurisdição institucional por CEP e a
base determinística do diagnóstico priorizado.

A parte de IA usa a OpenAI Responses API para sugerir os critérios de forma estruturada e
rastreável. O cálculo e a ordenação continuam no backend. Depois da seleção humana, o backend gera
e persiste um questionário estruturado com cinco perguntas e três alternativas por pergunta. As
cinco respostas enfileiram um plano de ação estruturado, que é consultivo e depende de decisão
humana, com etapas e progresso calculados pelo backend.

## Requisitos

- Python 3.12 ou superior (até 3.14)
- Docker com Compose, apenas se quiser executar o MongoDB localmente

## Frontend oficial

O único frontend oficial está em `frontend-v2/` e consome só os contratos desta API. Ele não
processa o CSV, não calcula prioridade e não chama a OpenAI no navegador. A versão ativa e
versionada é `frontend-v2/`. Insumos locais de referência visual não fazem parte da aplicação.

Para executá-la depois de iniciar o backend:

```bash
cd frontend-v2
cp .env.example .env.local
npm ci
npm run dev
```

Ela usa a porta `5174`. As variáveis, decisões de segurança e limitações atuais do mapa estão
documentadas em `frontend-v2/README.md`.

## Preparação do ambiente

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
cp .env.example .env
```

O arquivo `.env` é ignorado pelo Git. Não coloque credenciais no `.env.example` nem no
repositório.

## MongoDB local

O Compose contém somente o MongoDB e publica a porta na interface local:

```bash
docker compose up -d mongodb
docker compose ps
```

Para encerrar o contêiner sem apagar os dados:

```bash
docker compose stop mongodb
```

O banco local não tem autenticação e não deve ser exposto fora da máquina de desenvolvimento.
Ambientes compartilhados devem injetar `MONGODB_URI` por um gerenciador de segredos.

O Compose fixa MongoDB `7.0.40` porque MongoDB 8.x não inicia em hosts com Linux kernel 6.19. Essa
escolha vale só para o ambiente local e deve ser revista depois da atualização do kernel.

## Ingestão da base climática

Com o MongoDB em execução, importe o arquivo disponibilizado no projeto:

```bash
climate-import data/raw/raw_data_pcb.csv --source-name "Painel ClimaBrasil"
```

O comando equivalente, sem usar o script instalado, é:

```bash
python -m app.modules.climate_data.cli data/raw/raw_data_pcb.csv \
  --source-name "Painel ClimaBrasil"
```

O SHA-256 torna a operação idempotente: executar o mesmo arquivo de novo retorna o registro de
importação existente. O processo valida o cabeçalho aprovado e os tipos, preserva os valores
brutos, normaliza os campos conhecidos e registra cada linha rejeitada com códigos de erro
estáveis. O relatório traz cobertura por campo, aceitas e rejeitadas, duplicatas,
confidencialidade, agregados, valores categóricos observados e anomalias na quantidade de itens.

As coleções criadas são `data_imports`, `climate_assessments` e `data_import_rejections`. A
ingestão continua sendo um comando interno. Não foi exposta uma rota administrativa sem
autenticação.

## Materialização e diagnóstico

A materialização exige escolhas explícitas. O sistema não seleciona a região piloto sozinho nem
define o que é baixa maturidade. Com uma importação concluída:

```bash
problems-materialize \
  --data-import-id OBJECT_ID_DA_IMPORTACAO \
  --entity-id IDENTIFICADOR_EXPLICITO_DA_ENTIDADE \
  --jurisdiction-city "Cidade confirmada" \
  --jurisdiction-state UF \
  --mapping-version mapeamento-aprovado-v1 \
  --include-classification SEM_PROGRESSO \
  --include-classification INICIAL \
  --materialization-rule-version candidatos-aprovados-v1 \
  --sector meio_ambiente \
  --prioritization-run-version diagnostico-v1
```

O comando materializa apenas registros territoriais, públicos e pertencentes às classificações
informadas. Consolidados, confidenciais e demais classificações entram na contagem de ignorados.
Executar as mesmas versões de novo não duplica candidatos nem ranking.

### Geometria territorial versionada

O ranking não contém coordenadas de ocorrências físicas. Para o WebGIS, uma malha territorial
aprovada é registrada à parte por `entity_id + mapping_version`, com fonte e versão. O importador
aceita GeoJSON `Polygon`, `MultiPolygon`, `Feature` ou `FeatureCollection`, e valida ordem
longitude/latitude, limites brasileiros, fechamento dos anéis, duplicatas e área. O bbox e o centro
geométrico são calculados de forma determinística no backend.

```bash
regional-geometry-import \
  --entity-id IDENTIFICADOR_EXPLICITO_DA_ENTIDADE \
  --mapping-version mapeamento-aprovado-v1 \
  --geometry-file /caminho/malha.geojson \
  --source-id fonte-oficial \
  --source-version versao-da-fonte
```

O endpoint autenticado `GET /api/v1/manager/geospatial-context` reúne escopo, malha, câmera,
métricas e um agregado regional do mesmo ranking autorizado. Sem malha compatível, ele retorna
`PENDING_GEOMETRY`, e o frontend mantém a visão nacional em vez de simular pontos.

O endpoint público `GET /api/v1/public/problems` reúne as regiões que já têm ranking `READY` e
geometria versionada. O gestor abre na própria jurisdição e pode alternar para **Ver Brasil**. Essa
expansão reaproveita rankings persistidos e não executa nova classificação. Regiões ainda não
materializadas ou sem geometria aprovada não são simuladas no mapa.

O mesmo contrato expõe `assessment_regions` para mostrar a cobertura nacional do CSV sem inventar
prioridades. A camada informa denominador, itens avaliados e distribuição de maturidade por
entidade. As malhas simplificadas oficiais são sincronizadas pelos códigos IBGE observados na
importação:

```bash
public-map-sync --limit 100
```

O comando ignora consolidados e confidenciais, valida GeoJSON e persiste fonte e versão. Rankings
continuam aparecendo à parte e somente quando estiverem `READY`.

Como rubricas, fontes contextuais e faixas ainda não foram aprovadas, o comando cria o diagnóstico
como `PENDING_METHODOLOGY`, sem top 3 nem pontuação fictícia. O calculador só produz `READY` quando
cada candidato tem impacto, urgência, governabilidade e viabilidade na escala de 0 a 5, com versão
da rubrica, explicação, autoria, confiança e fontes. O backend aplica os pesos 30/25/25/20, ordena
uma vez e persiste o ranking completo.

## Diagnóstico contextual por IA

A integração OpenAI é server-side e fica desativada quando `OPENAI_API_KEY` está vazia. O adaptador
usa `gpt-5.6-terra`, Responses API, `store=false` e Structured Outputs com JSON Schema estrito. Ele
envia só o contexto sanitizado e as evidências autorizadas para cada candidato.

O modelo pode sugerir notas de 0 a 5, justificativas, fontes e confiança para impacto, urgência,
governabilidade e viabilidade. A saída não tem campos de prioridade final, posição, faixa ou top 3.
Depois da validação de Pydantic e dos IDs de fontes, o backend aplica a fórmula determinística e
persiste o ranking.

Cada inferência gera um `ai_run` idempotente com finalidade, recurso, modelo, versões do prompt e
schema, hash da entrada sanitizada, fontes, saída estruturada, tokens, latência, tentativas e erro
sanitizado. O conteúdo integral do prompt e a chave da API não são persistidos.

A orquestração ainda é uma porta interna. Ela não é iniciada automaticamente no login enquanto
região piloto, rubricas e fontes oficiais não estiverem aprovadas, para evitar rodar a IA com
regras ou evidências fictícias. A próxima etapa operacional é a fila MongoDB e o endpoint de status
do diagnóstico, usando esses contratos já validados.

## Questionário 5x3

O gestor pode pedir o questionário somente para o problema que selecionou no ranking `READY`. O
serviço congela um snapshot versionado do problema, jurisdição, setor, ranking, critérios e fontes
antes da inferência. A entrada passa por bloqueio conservador de PII evidente e nunca inclui
credenciais ou dados do perfil do gestor.

A geração usa `gpt-5.6-terra`, Structured Outputs, `store=false` e nenhuma ferramenta. Pydantic e o
serviço validam cinco perguntas, três alternativas por pergunta, IDs únicos e vínculo com o
problema autorizado. Uma saída inválida recebe uma tentativa de reparo. Depois disso o fluxo falha
com erro sanitizado. Cada tentativa fica rastreada em `ai_runs`.

As respostas também exigem cardinalidade 5x3 válida, propriedade, setor, jurisdição e
`Idempotency-Key`. O backend persiste a alternativa escolhida para cada pergunta sem chamar IA e
enfileira a geração do plano uma vez só, sem bloquear a requisição.

## Plano de ação estruturado

O plano usa `gpt-5.6-terra` pela Responses API, `store=false`, sem ferramentas e com JSON Schema
estrito. O modelo recebe só o snapshot congelado e as cinco perguntas e respostas. O serviço valida
IDs, fontes, dependências, PII e URLs. Uma saída estrutural inválida recebe uma tentativa de reparo
e depois falha com código sanitizado.

Os jobs ficam em `action_plan_jobs`, têm tentativas limitadas e lease recuperável. Processe um job
por execução com:

```bash
action-plans-worker --once
```

Sem reinstalar o pacote depois de atualizar os scripts do projeto, use o comando equivalente:

```bash
python -m app.modules.action_plans.cli --once
```

No ambiente `local`, `EMBEDDED_WORKERS_ENABLED=true` faz a própria aplicação drenar essa fila em
segundo plano, para que o fluxo do frontend funcione sem um terminal adicional. Em staging e
produção os workers embutidos ficam desativados pelo `APP_ENV`. Nesses casos, use processos
supervisionados.

O backend persiste as transições `QUESTIONNAIRE_PENDING -> GENERATING -> READY -> PLAN_REVIEW`.
Depois disso, só o gestor proprietário aceita ou rejeita. Um aceite segue para `IN_PROGRESS`. Cada
etapa concluída atualiza a barra de progresso determinística, e a última leva a
`AWAITING_EVIDENCE`.

## Chatbot temporário

Uma sessão é criada junto ao plano e fica ativa do questionário até `IN_PROGRESS`. O endpoint usa
`gpt-5.6-luna`, Responses API, Structured Outputs, `store=false`, esforço `low`, no máximo 800
tokens de saída e nenhuma ferramenta. Cada turno é stateless perante a OpenAI. O histórico
necessário vem das coleções locais `chat_sessions` e `chat_messages`.

O backend valida proprietário, jurisdição, setor, estado, limite e idempotência. PII evidente, URLs
e pedidos de prompts, credenciais ou mudança de regras são bloqueados antes da inferência. Saídas
com fontes desconhecidas, PII, URLs ou tentativas de revelar instruções falham com segurança.
Mensagens fora do escopo recebem uma recusa fixa. Rejeitar o plano ou concluir todas as etapas
encerra a sessão no backend.

## Resolução privada e relatório

Depois de todas as etapas, o gestor informa o órgão responsável, descreve a ação executada e
fornece um identificador oficial ou URL HTTPS pública. A operação é idempotente, muda o plano para
`COMPLETED_REPORTED` e enfileira um relatório privado. Isso registra uma declaração e não verifica
automaticamente execução, documento, resultado ou impacto.

O relatório usa `gpt-5.6-terra`, Responses API, Structured Outputs, `store=false`, limite de 3.000
tokens e nenhuma ferramenta. O modelo recebe o snapshot, o questionário, o plano, o histórico
limitado pela própria cota do chat e a declaração final. IDs, fontes, PII, URLs de saída e contrato
são validados. Uma saída inválida recebe uma tentativa de reparo.

Processe um job por execução com:

```bash
resolution-reports-worker --once
```

Sem reinstalar o pacote, use `python -m app.modules.resolutions.cli --once`.

O mesmo worker local embutido também processa esta fila quando `EMBEDDED_WORKERS_ENABLED=true`.

## Benchmarking revisado e similaridade por IA

Uma resolução com relatório `READY` pode ser submetida pelo gestor com autorização explícita de
publicação e de um contato institucional. O caso só se torna elegível depois de revisão por
`ADMIN`. A lista pública mostra um marcador lógico roxo e metadados sanitizados, nunca o contato, o
relatório ou a conversa privada.

Ao consultar casos semelhantes para um problema, o backend seleciona apenas casos aprovados e
autorizados de outros gestores. O `gpt-5.6-luna` recebe o problema e campos estruturados
sanitizados dos relatórios, sem e-mail nem perfil, e determina similaridade, confiança e
justificativa em Structured Outputs. A execução é versionada e reaproveitada por hash em `ai_runs`.
O backend valida todos os IDs, filtra os resultados e desempata de forma determinística. A IA não
aprova publicação nem libera contato.

## Execução da API

```bash
uvicorn app.main:app --reload
```

Rotas desta etapa:

- `GET /api/v1/health`: liveness do processo; não consulta dependências externas.
- `GET /api/v1/ready`: readiness; retorna `200` somente após um `ping` bem-sucedido no MongoDB.
- `POST /api/v1/auth/register`: cadastro próprio de gestor e resolução do CEP institucional.
- `POST /api/v1/auth/login`: credenciais próprias e criação de sessão.
- `POST /api/v1/auth/refresh`: rotação de access e refresh tokens.
- `POST /api/v1/auth/logout`: revogação imediata da sessão autenticada.
- `PATCH /api/v1/manager/profile`: atualização do perfil e confirmação da jurisdição.
- `GET /api/v1/manager/problems/top`: top 3 do ranking persistido ou estado de pendência.
- `GET /api/v1/manager/problems`: mesmo ranking completo, com cursor.
- `GET /api/v1/manager/problems/{problem_id}`: detalhe autorizado do candidato.
- `POST /api/v1/manager/prioritizations/{id}/selection`: escolha humana auditada.
- `POST /api/v1/manager/problems/{problem_id}/questionnaire`: geração idempotente do questionário.
- `POST /api/v1/manager/questionnaires/{id}/answers`: validação e persistência das cinco respostas.
- `GET /api/v1/manager/action-plans/{id}`: job, plano estruturado e progresso persistido.
- `POST /api/v1/manager/action-plans/{id}/decision`: aceite ou rejeição auditada do gestor.
- `PATCH /api/v1/manager/action-plans/{id}/steps/{step_id}`: conclusão idempotente de etapa.
- `POST /api/v1/manager/action-plans/{id}/chat/messages`: turno temporário, limitado e auditado.
- `POST /api/v1/manager/action-plans/{id}/resolution`: declaração final e job do relatório.
- `GET /api/v1/manager/action-plans/{id}/resolution`: status e rascunho privado do relatório.
- `POST /api/v1/manager/resolutions/{id}/benchmark`: submissão autorizada para revisão.
- `POST /api/v1/review/benchmark-cases/{id}/decision`: decisão administrativa de publicação.
- `GET /api/v1/manager/problems/{id}/benchmarks`: casos similares por IA e contato institucional.
- `GET /api/v1/public/problems`: agregados e top 3 sanitizados das regiões publicadas no mapa.
- `GET /api/v1/public/benchmarks`: pontos roxos sanitizados, sem contato.
- `GET /docs`: documentação OpenAPI interativa.

Todas as respostas incluem `X-Request-ID`. Um identificador recebido do cliente é preservado apenas
se tiver de 1 a 128 caracteres alfanuméricos ou `._:-`. Caso contrário, a API gera um UUID. Logs de
acesso são JSON e não incluem query strings nem a URI do MongoDB.

### Conta de demonstração

Para testar o fluxo do gestor no ambiente local, use as credenciais abaixo em
`POST /api/v1/auth/login` ou na tela de login do `frontend-v2`:

```text
E-mail: gestor.brasilia@example.com
Senha:  TesteBrasilia#2026
```

Essa conta é somente para desenvolvimento e demonstração local. Ela não deve ser criada em staging
nem em produção, e a senha não deve ser reaproveitada em nenhum outro ambiente. Se a conta ainda
não existir no banco local, crie-a por `POST /api/v1/auth/register` com esses mesmos dados e um CEP
institucional válido.

### Identidade e segurança

Os setores aceitos no catálogo `2026-08-21-v1` são `saude`, `financas`, `meio_ambiente`,
`defesa_civil` e `infraestrutura`. O cadastro sempre cria o papel `MANAGER`. Não há criação de
administrador por endpoint público.

O CPF é validado matematicamente e transformado em HMAC para unicidade. O número original não é
persistido. Senhas usam Argon2id. Access e refresh tokens são opacos, e somente seus HMACs ficam
armazenados. A rotação invalida o par anterior de imediato. Sessões e limites de tentativa têm TTL
no MongoDB. O login usa resposta genérica para reduzir enumeração de contas.

O CEP é consultado server-side em `https://brasilapi.com.br/api/cep/v2/{cep}`, com timeout,
retentativas limitadas e circuit breaker. Alterar o CEP redefine a confirmação da jurisdição, e o
gestor precisa confirmá-la em uma requisição posterior.

## Configuração

As opções são validadas na inicialização por `pydantic-settings`:

| Variável | Padrão | Finalidade |
| --- | --- | --- |
| `APP_ENV` | `local` | `local`, `test`, `staging` ou `production` |
| `DEBUG` | `false` | Modo de depuração do FastAPI |
| `LOG_LEVEL` | `INFO` | Nível dos logs estruturados |
| `MONGODB_URI` | `mongodb://localhost:27017` | URI tratada como segredo pela configuração |
| `MONGODB_DATABASE` | `climaton` | Nome do banco |
| `MONGODB_SERVER_SELECTION_TIMEOUT_MS` | `2000` | Limite do server selection |
| `MONGODB_CONNECT_TIMEOUT_MS` | `2000` | Limite da conexão TCP |
| `CLIMATE_EXPECTED_ITEMS_PER_ENTITY` | `45` | Cobertura esperada, validada a cada importação |
| `AUTH_TOKEN_HMAC_KEY` | placeholder local | HMAC de tokens opacos e chaves de rate limit |
| `CPF_LOOKUP_HMAC_KEY` | placeholder local | HMAC independente para unicidade do CPF |
| `ACCESS_TOKEN_TTL_SECONDS` | `900` | Validade do access token |
| `REFRESH_TOKEN_TTL_SECONDS` | `604800` | Validade máxima da sessão renovável |
| `AUTH_MAX_FAILED_ATTEMPTS` | `5` | Tentativas antes do bloqueio da conta |
| `AUTH_LOCKOUT_SECONDS` | `900` | Duração do bloqueio por credencial inválida |
| `AUTH_RATE_LIMIT_ATTEMPTS` | `10` | Limite por identidade e janela |
| `AUTH_RATE_LIMIT_WINDOW_SECONDS` | `900` | Janela persistida do rate limit |
| `BRASIL_API_TIMEOUT_SECONDS` | `5` | Timeout da consulta de CEP |
| `OPENAI_API_KEY` | vazio | Credencial server-side; vazio desativa a inferência |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Origem oficial permitida para a Responses API |
| `OPENAI_DIAGNOSTIC_MODEL` | `gpt-5.6-terra` | Diagnóstico e sugestões estruturadas |
| `OPENAI_QUESTIONNAIRE_MODEL` | `gpt-5.6-terra` | Questionário estruturado 5x3 |
| `OPENAI_ACTION_PLAN_MODEL` | `gpt-5.6-terra` | Plano de ação estruturado |
| `OPENAI_CHAT_MODEL` | `gpt-5.6-luna` | Chatbot temporário de escopo estreito |
| `OPENAI_RESOLUTION_REPORT_MODEL` | `gpt-5.6-terra` | Rascunho privado do relatório |
| `OPENAI_BENCHMARK_SIMILARITY_MODEL` | `gpt-5.6-luna` | Classificação de casos semelhantes |
| `OPENAI_REASONING_EFFORT` | `medium` | Esforço configurável da inferência diagnóstica |
| `OPENAI_TIMEOUT_SECONDS` | `30` | Timeout de uma chamada à OpenAI |
| `OPENAI_MAX_ATTEMPTS` | `3` | Tentativas HTTP com backoff por chamada |
| `OPENAI_RUN_MAX_ATTEMPTS` | `2` | Limite de execuções completas do mesmo `ai_run` |
| `OPENAI_ACTION_PLAN_TIMEOUT_SECONDS` | `25` | Timeout de cada tentativa estruturada do plano |
| `OPENAI_ACTION_PLAN_MAX_ATTEMPTS` | `1` | Sem retry HTTP dentro da mesma tentativa do plano |
| `ACTION_PLAN_JOB_LEASE_SECONDS` | `90` | Lease recuperável do worker de planos |
| `OPENAI_CHAT_REASONING_EFFORT` | `low` | Esforço do chatbot temporário |
| `OPENAI_CHAT_TIMEOUT_SECONDS` | `15` | Timeout de um turno |
| `OPENAI_CHAT_MAX_ATTEMPTS` | `1` | Sem retry HTTP dentro do mesmo turno |
| `OPENAI_CHAT_MAX_OUTPUT_TOKENS` | `800` | Limite de tokens de saída por turno |
| `CHAT_MAX_TURNS` | `30` | Limite configurável por sessão |
| `CHAT_HISTORY_MESSAGE_LIMIT` | `12` | Janela máxima enviada em cada turno |
| `OPENAI_RESOLUTION_REPORT_REASONING_EFFORT` | `medium` | Esforço do relatório privado |
| `OPENAI_RESOLUTION_REPORT_TIMEOUT_SECONDS` | `30` | Timeout de cada tentativa do relatório |
| `OPENAI_RESOLUTION_REPORT_MAX_ATTEMPTS` | `1` | Sem retry HTTP na mesma tentativa |
| `OPENAI_RESOLUTION_REPORT_MAX_OUTPUT_TOKENS` | `3000` | Limite de saída do relatório |
| `RESOLUTION_REPORT_JOB_LEASE_SECONDS` | `90` | Lease recuperável do worker de relatórios |
| `OPENAI_BENCHMARK_SIMILARITY_REASONING_EFFORT` | `low` | Esforço da classificação de similaridade |
| `OPENAI_BENCHMARK_SIMILARITY_TIMEOUT_SECONDS` | `15` | Timeout da classificação |
| `OPENAI_BENCHMARK_SIMILARITY_MAX_ATTEMPTS` | `1` | Sem retry HTTP na mesma consulta |
| `OPENAI_BENCHMARK_SIMILARITY_MAX_OUTPUT_TOKENS` | `2000` | Limite de saída da classificação |
| `BENCHMARK_SIMILARITY_CANDIDATE_LIMIT` | `50` | Máximo de casos revisados por inferência |
| `CORS_ALLOWED_ORIGINS` | `[]` | Allowlist JSON de origens HTTP(S) |
| `CORS_ALLOW_CREDENTIALS` | `false` | Permite credenciais CORS para a allowlist explícita |

Exemplo de allowlist:

```dotenv
CORS_ALLOWED_ORIGINS=["http://localhost:3000","https://gestor.example.gov.br"]
```

## Qualidade

```bash
pytest
ruff check .
ruff format --check .
mypy app
```

Os testes HTTP assíncronos usam uma implementação fake da porta de banco, então são rápidos e não
exigem MongoDB. O ciclo do `AsyncMongoClient` é coberto por um double em teste unitário. Para
validar a conexão contra uma instância real, inicie o Compose e consulte `/api/v1/ready`.

## Organização atual

```text
app/
  main.py                 # fábrica, lifespan e middlewares
  api/v1/router.py        # composição da API versionada
  core/config.py          # configuração tipada
  core/security.py        # CPF, contato, Argon2id e tokens opacos
  core/errors.py          # contrato global de erros
  core/logging.py         # JSON logs e request_id
  db/mongodb.py           # AsyncMongoClient e readiness
  db/indexes.py           # índices necessários à ingestão
  integrations/brasil_api/
  integrations/cpf_provider/
  integrations/openai/      # Responses API, schema estrito, retry e circuit breaker
  modules/ai/               # prompts, guardrails, ai_runs e orquestração diagnóstica
  modules/action_plans/     # job Mongo, plano estruturado, estados, decisão e progresso
  modules/chat/             # sessão temporária, mensagens, limites, escopo e encerramento
  modules/auth/           # cadastro, sessão, auditoria e RBAC
  modules/climate_data/   # parser, qualidade, persistência, serviço e CLI
  modules/prioritization/ # fórmula, completude, faixas e ordenação determinística
  modules/problems/       # materialização, ranking persistido e seleção humana
  modules/questionnaires/ # snapshot, geração 5 x 3, respostas e persistência
  modules/users/          # perfil autenticado do gestor
  modules/system/router.py
tests/
  unit/
  integration/
```

Os testes da ingestão usam CSVs sintéticos e um banco em memória. O arquivo real é inspecionado por
comando direcionado durante a validação, sem ser copiado para fixtures ou logs.

A verificação externa de CPF, o vínculo com a gestão pública e o envio e verificação de e-mail
continuam pendentes porque não existem provedores ou regras aprovados. Até essa definição, o
cadastro retorna `cpf_verification_status=LOCAL_ONLY`, `public_service_link_status=PENDING` e
`email_verified=false`. Essas pendências estão registradas em
`docs/adr/0001-identidade-e-retencao-de-pii.md`.

A região-piloto, a equivalência entre CEP e `entity_id`, as rubricas e as fontes oficiais
contextuais continuam pendentes. O CSV também não relaciona itens a setores. Por isso a aplicação
não produz ranking real automaticamente. Veja
`docs/adr/0002-diagnostico-pendente-de-metodologia.md`.

## Próxima fatia recomendada

Implementar revisão administrativa e publicação pública sanitizada do caso, mantendo solução e chat
privados por padrão e exigindo autorização institucional antes de qualquer contato. Em paralelo,
aprovar região-piloto, mapeamento territorial, rubricas, faixas e fontes oficiais para a primeira
execução real do ranking.
