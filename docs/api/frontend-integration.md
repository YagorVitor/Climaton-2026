# Integração frontend — API ClimatonBrasil

Contrato de integração baseado no OpenAPI 3.1 gerado pela aplicação e no comportamento atual do
backend em 22/08/2026. O prefixo de todas as rotas implementadas é `/api/v1`.

Status deste documento:

- **Implementada:** registrada no OpenAPI e disponível no backend.
- **Interna:** existe como serviço ou comando do backend, sem rota HTTP.
- **Não implementada:** requisito planejado; ainda não existe contrato para integração.

Não trate uma rota interna ou planejada como disponível. A fonte executável continua sendo
`GET /docs`, `GET /openapi.json` e o OpenAPI produzido pela versão implantada.

## Inventário e compatibilidade

| Domínio | Backend atual | Integração do frontend |
| --- | --- | --- |
| Liveness e readiness | 2 rotas implementadas | Disponível |
| Cadastro e sessão | 5 rotas implementadas | Inclui consulta do perfil atual por `GET /auth/me` |
| Assistente regional | 2 rotas implementadas | Leitura de agregados públicos da região; independe de ranking |
| Perfil do gestor | 1 rota implementada | Disponível |
| Contexto geoespacial | 1 rota implementada | Disponível com escopo autenticado; malha pode estar pendente |
| Top 3, ranking e detalhe | 3 rotas implementadas | Disponível quando houver diagnóstico `READY` |
| Seleção humana | 1 rota implementada | Disponível quando houver diagnóstico `READY` |
| Diagnóstico por OpenAI | Serviço interno, sem rota/job | Não integrar ainda |
| Contestação | Não implementada | Não integrar ainda |
| Questionário 5 × 3 | 2 rotas implementadas | Disponível após a seleção humana |
| Plano e etapas | 3 rotas implementadas | Disponível após as cinco respostas |
| Chatbot temporário | 1 rota implementada | Disponível durante questionário/plano ativo |
| Resolução e relatório privado | 2 rotas implementadas | Disponível após todas as etapas |
| Benchmarking revisado | 4 rotas implementadas | Ponto público sem contato; modal autenticado |
| Visão pública/cidadão | 2 rotas públicas de leitura | Regiões com ranking `READY` e geometria aprovada; benchmarks revisados |

Total validado no OpenAPI: **28 operações HTTP implementadas**.

## Convenções globais

### Headers

| Header | Quando usar | Contrato |
| --- | --- | --- |
| `Content-Type: application/json` | Requisições com corpo | Obrigatório para JSON |
| `Authorization: Bearer <access_token>` | Rotas autenticadas | Token opaco retornado pelo login/refresh |
| `X-Request-ID` | Opcional em qualquer rota | Aceita 1–128 caracteres em `[A-Za-z0-9._:-]` |
| `Idempotency-Key` | Questionário, respostas, chat e resolução | Obrigatório; 16–128 caracteres em `[A-Za-z0-9._:-]` |

Toda resposta contém `X-Request-ID`. Se o valor recebido estiver ausente ou for inválido, o
backend gera um UUID. O frontend deve guardar esse identificador junto a erros reportados pelo
usuário, sem associá-lo a CPF, senha ou tokens.

No questionário, reutilizar a mesma `Idempotency-Key` com a mesma entrada retorna o registro já
persistido, sem nova inferência ou nova submissão. Reutilizá-la com entrada diferente retorna
`409 IDEMPOTENCY_KEY_CONFLICT`. Não compartilhe chaves entre gestores nem as registre em analytics.

### Contrato global de erro

Erros tratados usam:

```json
{
  "error": {
    "code": "CODIGO_ESTAVEL",
    "message": "Mensagem segura.",
    "request_id": "request-id-sintetico",
    "details": [
      {
        "location": ["body", "campo"],
        "message": "Descrição da validação.",
        "type": "validation_type"
      }
    ]
  }
}
```

`details` aparece somente quando aplicável. Códigos globais:

| HTTP | Código | Significado |
| --- | --- | --- |
| 401 | `INVALID_SESSION` | Bearer ausente, expirado, revogado ou inválido |
| 403 | `FORBIDDEN` | Papel autenticado sem autorização |
| 422 | `VALIDATION_ERROR` | Path, query ou corpo inválido |
| 500 | `INTERNAL_ERROR` | Falha inesperada sem detalhes internos |
| 503 | `SERVICE_UNAVAILABLE` | Dependência essencial indisponível |

Observação de contrato: o handler de runtime padroniza também erros 422 no envelope acima. O
OpenAPI gerado automaticamente ainda apresenta `HTTPValidationError` como schema padrão em
algumas operações; o frontend deve consumir o envelope efetivamente retornado e essa divergência
de documentação deverá ser corrigida no backend.

### Valores compartilhados

Setores aceitos:

```text
saude | financas | meio_ambiente | defesa_civil | infraestrutura
```

Estados do diagnóstico:

| Estado | Comportamento do frontend |
| --- | --- |
| `PENDING_CONFIGURATION` | Mostrar que não há configuração aprovada para jurisdição/setor; `items=[]` |
| `PENDING_METHODOLOGY` | Mostrar metodologia pendente; não exibir ranking, cor ou recomendação |
| `PENDING_EVIDENCE` | Mostrar evidências insuficientes; não exibir ranking fictício |
| `READY` | Renderizar top 3/lista/detalhe do ranking persistido |

Faixas de prioridade:

```text
RED    = prioridade alta
YELLOW = prioridade média
GREEN  = prioridade menor
```

Prioridade não é progresso. `priority_band` representa a posição relativa no diagnóstico. Já
`maturity_status` representa o estágio de governança (`SEM_PROGRESSO`, `INICIAL`,
`INTERMEDIARIO` ou `AVANCADO`, conforme a fonte). Nunca use a cor da prioridade como indicação de
execução concluída.

Campos decimais de diagnóstico, como `priority_score`, `coverage`, `confidence` e
`source_score_value`, são serializados como **strings decimais** no JSON. Converta-os
explicitamente no cliente quando necessário.

## Sistema

### `GET /api/v1/health`

**Status:** implementada, pública.

Finalidade: verificar se o processo HTTP está vivo. Não consulta MongoDB nem OpenAI.

- Autenticação: não.
- Headers obrigatórios: nenhum.
- Path/query/body: nenhum.
- Sucesso: `200 OK`.

```json
{"status":"ok"}
```

Erros possíveis: `500 INTERNAL_ERROR` em falha inesperada. Não use esta rota para decidir se o
backend consegue atender operações que dependem do banco.

### `GET /api/v1/ready`

**Status:** implementada, pública.

Finalidade: confirmar que a dependência essencial MongoDB responde a `ping`.

- Autenticação: não.
- Headers obrigatórios: nenhum.
- Path/query/body: nenhum.
- Sucesso: `200 OK`.

```json
{"status":"ready"}
```

Erros:

- `503 SERVICE_UNAVAILABLE`: MongoDB não respondeu ou a conexão não foi inicializada.
- `500 INTERNAL_ERROR`: falha inesperada.

A resposta não expõe endereço, credencial ou diagnóstico interno do banco.

## Autenticação e sessão

### `POST /api/v1/auth/register`

**Status:** implementada, pública.

Finalidade: cadastrar um gestor com autenticação própria e resolver a jurisdição institucional
pelo CEP.

- Autenticação: não.
- Headers: `Content-Type: application/json`.
- Path/query: nenhum.
- Corpo obrigatório:

| Campo | Tipo/regras |
| --- | --- |
| `full_name` | string, 1–200 caracteres |
| `cpf` | string, 11–18 caracteres; dígitos validados |
| `email` | e-mail válido |
| `phone` | string, 10–20 caracteres |
| `password` | string, 12–256 caracteres |
| `cep` | string, 8–10 caracteres |
| `sector` | enum de setor |

Exemplo ilustrativo sem dados reais:

```json
{
  "full_name": "<nome_sintetico>",
  "cpf": "<cpf_sintetico_valido>",
  "email": "<email_sintetico>",
  "phone": "<telefone_sintetico>",
  "password": "<senha_forte_sintetica>",
  "cep": "<cep_institucional_sintetico>",
  "sector": "meio_ambiente"
}
```

Sucesso: `201 Created`, envelope `RegistrationResponse`:

```json
{
  "user": {
    "id": "<user_id>",
    "full_name": "<nome>",
    "email": "<email>",
    "phone": "<telefone>",
    "sector": "meio_ambiente",
    "jurisdiction": {"cep":"<cep>","city":"<cidade>","state":"DF"},
    "jurisdiction_confirmed": false,
    "role": "MANAGER",
    "email_verified": false,
    "cpf_verification_status": "LOCAL_ONLY",
    "public_service_link_status": "PENDING",
    "created_at": "<data-utc>"
  }
}
```

Erros:

- `409 REGISTRATION_UNAVAILABLE`: e-mail ou CPF já utilizado; a mensagem não revela qual.
- `422 VALIDATION_ERROR`: formato ou regra local inválida.
- `422 CEP_NOT_FOUND`: CEP institucional não localizado.
- `429 AUTH_RATE_LIMITED`: limite de tentativas excedido.
- `503 CEP_SERVICE_UNAVAILABLE`: BrasilAPI indisponível/contrato inválido.
- `503 SERVICE_UNAVAILABLE`: serviço de identidade/banco indisponível.

Segurança: nunca persistir a senha ou o CPF em estado global, analytics, logs ou ferramentas de
monitoramento do frontend.

### `POST /api/v1/auth/login`

**Status:** implementada, pública.

Finalidade: validar credenciais e criar uma sessão revogável.

- Autenticação: não.
- Headers: `Content-Type: application/json`.
- Corpo:

```json
{"email":"<email_sintetico>","password":"<senha_sintetica>"}
```

Sucesso: `200 OK`, envelope `LoginResponse` com `user` no formato acima e:

```json
{
  "tokens": {
    "token_type": "bearer",
    "access_token": "<access_token>",
    "refresh_token": "<refresh_token>",
    "expires_in": 900
  }
}
```

Erros:

- `401 INVALID_CREDENTIALS`: credencial incorreta, conta bloqueada ou inativa.
- `429 AUTH_RATE_LIMITED`: limite de tentativas excedido.
- `503 SERVICE_UNAVAILABLE`: serviço de identidade/banco indisponível.

Não diferenciar usuário inexistente de senha incorreta na interface.

### `POST /api/v1/auth/refresh`

**Status:** implementada, pública com posse do refresh token.

Finalidade: rotacionar o par de tokens. O refresh anterior deixa de ser válido.

- Headers: `Content-Type: application/json`.
- Corpo:

```json
{"refresh_token":"<refresh_token_atual>"}
```

Sucesso: `200 OK`, `TokenResponse`:

```json
{
  "token_type": "bearer",
  "access_token": "<novo_access_token>",
  "refresh_token": "<novo_refresh_token>",
  "expires_in": 900
}
```

Erros:

- `401 INVALID_SESSION`: refresh expirado, revogado, reutilizado ou inválido.
- `422 VALIDATION_ERROR`: corpo inválido.
- `503 SERVICE_UNAVAILABLE`: serviço de identidade/banco indisponível.

O cliente deve substituir os dois tokens de forma atômica e nunca reutilizar o refresh anterior.

### `POST /api/v1/auth/logout`

**Status:** implementada, autenticada.

Finalidade: revogar a sessão correspondente ao access token.

- Papel: qualquer identidade autenticada ativa.
- Header: `Authorization: Bearer <access_token>`.
- Path/query/body: nenhum.
- Sucesso: `204 No Content`, corpo vazio.

Erros:

- `401 INVALID_SESSION`: bearer ausente, inválido, expirado ou revogado.
- `503 SERVICE_UNAVAILABLE`: serviço de identidade/banco indisponível.

Após qualquer resposta de logout, o frontend deve limpar seu estado local de autenticação.

## Perfil do gestor

### `PATCH /api/v1/manager/profile`

**Status:** implementada, autenticada.

Finalidade: alterar campos autorizados do perfil e confirmar a jurisdição institucional.

- Papel: `MANAGER`.
- Headers: `Authorization: Bearer <access_token>` e `Content-Type: application/json`.
- Corpo: pelo menos um dos campos `full_name`, `phone`, `cep`, `sector` ou
  `jurisdiction_confirmed`.

Exemplos:

```json
{"sector":"infraestrutura"}
```

```json
{"cep":"<novo_cep_institucional>"}
```

```json
{"jurisdiction_confirmed":true}
```

Sucesso: `200 OK`, `UserResponse` completo.

Regras importantes:

- alterar o CEP resolve uma nova jurisdição e força `jurisdiction_confirmed=false`;
- não é permitido enviar um novo CEP e `jurisdiction_confirmed=true` na mesma requisição;
- a confirmação deve ocorrer em uma segunda requisição;
- mudar o setor altera o escopo do diagnóstico retornado posteriormente.

Erros:

- `401 INVALID_SESSION`;
- `403 FORBIDDEN` para papel diferente de `MANAGER`;
- `404 USER_NOT_FOUND`;
- `422 VALIDATION_ERROR`;
- `422 CEP_NOT_FOUND`;
- `503 CEP_SERVICE_UNAVAILABLE` ou `SERVICE_UNAVAILABLE`.

## Problemas e ranking

Na composição atual, `GET /manager/problems/top` prepara automaticamente a seleção inicial
`governance-gap-v1` quando não existe diagnóstico completo. Usa a base pública vigente, com
confirmação territorial, e retorna o top 3 persistido. A versão inicial ordena lacunas de maturidade:
sem progresso antes de inicial, com desempate pela ordem da fonte. Não estima os quatro critérios:
suas notas são nulas, a cobertura é zero e a confiança não é informada. Os valores internos 100/50
codificam as duas classes de maturidade; exiba a maturidade observada e a explicação da regra.
Não apresente essa seleção como análise de impacto, urgência ou viabilidade. A versão inicial
permite seleção e questionário, mas não é publicada automaticamente em `/public/problems`.

Os prompts do questionário e plano agora são adaptativos ao problema escolhido. Os snapshots
incluem `source_region_name` e `source_region_type` para respeitar o recorte real da avaliação.
Consulte a ADR 0005 para as regras e a relação com o diagnóstico multicritério existente.

Todas as rotas desta seção exigem `MANAGER` autenticado e jurisdição confirmada. O backend busca a
execução mais recente correspondente exatamente à cidade, UF e setor atuais do gestor.

### Estrutura resumida de `RankedProblemResponse`

```json
{
  "id": "<problem_id>",
  "rank": 1,
  "axis_name": "<eixo>",
  "component_identifier": "<componente>",
  "item_identifier": "<item>",
  "description": "<descricao_publica>",
  "maturity_status": "SEM_PROGRESSO",
  "source_score_value": "0",
  "priority_score": "80.00",
  "priority_band": "RED",
  "coverage": "1.00",
  "confidence": "0.75",
  "criteria": [
    {
      "criterion": "IMPACT",
      "score": 4,
      "explanation": "<justificativa_sintetica>",
      "source_ids": ["<source_id>"],
      "author": "model",
      "ai_run_id": "<ai_run_id>",
      "confidence": "0.75"
    }
  ],
  "source": {
    "source_type": "climate_assessment",
    "data_import_id": "<data_import_id>",
    "climate_assessment_id": "<assessment_id>",
    "assessment_item_id": "<assessment_item_id>",
    "source_record_number": 1,
    "assessment_version": "<versao>"
  },
  "jurisdiction": {
    "entity_id": "<entity_id>",
    "entity_name": "<entidade>",
    "entity_type": "<tipo>",
    "city": "<cidade>",
    "state": "DF",
    "mapping_version": "<versao_mapeamento>"
  },
  "sector_context_status": "UNAVAILABLE_IN_SOURCE",
  "is_top_three": true,
  "is_recommended": true
}
```

`criteria` contém quatro entradas quando o diagnóstico está pronto. `author` pode ser `rule`,
`model` ou `human`. `ai_run_id` só aparece para autoria `model`.

### `GET /api/v1/manager/geospatial-context`

**Status:** implementada, autenticada.

Finalidade: fornecer uma única fonte regional para câmera, fronteira, agregado cartográfico e
métricas do ranking correspondente à jurisdição e ao setor do gestor. Não geocodifica no cliente,
não recalcula prioridade e não representa os problemas como ocorrências físicas.

- Papel: `MANAGER`.
- Header: `Authorization: Bearer <access_token>`.
- Path/query/body: nenhum.
- Sucesso: `200 OK`, `ManagerGeospatialContextResponse`.

Exemplo sintético de resposta pronta:

```json
{
  "status": "READY",
  "diagnostic_status": "READY",
  "prioritization_run_id": "<run_id>",
  "run_version": "<versao_ranking>",
  "scope": {
    "region_id": "<codigo_territorial>",
    "region_name": "<nome_regiao>",
    "region_type": "<tipo_territorial>",
    "country_code": "BR",
    "state_code": "DF",
    "city": "<cidade_confirmada>",
    "mapping_version": "<versao_mapeamento>"
  },
  "geometry": {
    "centroid": {"type": "Point", "coordinates": [-47.8, -15.8]},
    "bounding_box": {"coordinates": [-48.3, -16.1, -47.3, -15.5]},
    "boundary": {
      "type": "Polygon",
      "coordinates": [[[-48.0, -16.0], [-47.5, -16.0], [-47.5, -15.5], [-48.0, -15.5], [-48.0, -16.0]]]
    },
    "source_id": "<fonte_oficial>",
    "source_version": "<versao_fonte>"
  },
  "metrics": {
    "candidate_count": 10,
    "ranked_count": 10,
    "top_three_count": 3,
    "high_priority_count": 3,
    "medium_priority_count": 4,
    "lower_priority_count": 3,
    "complete_coverage_count": 8,
    "confidence_available_count": 9
  },
  "priority_clusters": [
    {
      "id": "regional-priorities:<run_id>",
      "position": {"type": "Point", "coordinates": [-47.8, -15.8]},
      "ranked_problem_count": 10,
      "high_priority_count": 3,
      "medium_priority_count": 4,
      "lower_priority_count": 3,
      "top_problem_ids": ["<problem_id_1>", "<problem_id_2>", "<problem_id_3>"]
    }
  ],
  "physical_problem_points_available": false
}
```

Estados de `status`: `PENDING_CONFIGURATION` quando não há diagnóstico do escopo atual,
`PENDING_DIAGNOSTIC` quando a execução ainda não está pronta, `PENDING_GEOMETRY` quando o ranking
existe mas não há malha da mesma `mapping_version`, e `READY` quando ranking e geometria estão
disponíveis. `geometry.boundary` pode ser `Polygon` ou `MultiPolygon`.

Erros: `401 INVALID_SESSION`, `403 FORBIDDEN` e `503 SERVICE_UNAVAILABLE`. O header de resposta
`X-Request-ID` segue o contrato global. Coordenadas usam sempre `[longitude, latitude]`; a malha
tem proveniência e os pontos individuais permanecem indisponíveis enquanto não houver fonte
específica e autorizada.

### `GET /api/v1/manager/problems/top`

**Status:** implementada, autenticada.

Finalidade: retornar os três primeiros itens do ranking completo persistido. Não executa uma
segunda classificação.

- Papel: `MANAGER`.
- Header: `Authorization: Bearer <access_token>`.
- Path/query/body: nenhum.
- Sucesso: `200 OK`, `DiagnosticResponse`.

Quando `READY`:

```json
{
  "status": "READY",
  "prioritization_run_id": "<run_id>",
  "run_version": "<versao>",
  "input_hash": "<sha256>",
  "rubric_version": "<rubrica>",
  "weights_version": "climaton-priority-weights-v1",
  "band_rules": {"red_min":"70","yellow_min":"40","version":"<faixas>"},
  "sector": "meio_ambiente",
  "recommended_problem_id": "<problem_id>",
  "items": ["<ate_tres_RankedProblemResponse>"],
  "next_cursor": null
}
```

Quando pendente, a rota continua respondendo `200`, com `items=[]`, sem pontuação, cor ou
recomendação fictícia.

Erros:

- `401 INVALID_SESSION`;
- `403 FORBIDDEN`;
- `409 JURISDICTION_NOT_CONFIRMED`;
- `503 SERVICE_UNAVAILABLE`.

### `GET /api/v1/manager/problems`

**Status:** implementada, autenticada.

Finalidade: paginar o mesmo ranking completo usado pelo top 3. Não recalcula nem reclassifica.

- Papel: `MANAGER`.
- Header: `Authorization: Bearer <access_token>`.
- Query:

| Parâmetro | Regra |
| --- | --- |
| `limit` | inteiro de 1 a 100; padrão 20 |
| `cursor` | cursor opaco retornado em `next_cursor`; opcional |

Exemplo:

```http
GET /api/v1/manager/problems?limit=20&cursor=<cursor_opaco>
Authorization: Bearer <access_token>
```

Sucesso: `200 OK`, `DiagnosticResponse`. Enquanto houver outra página, `next_cursor` contém o
cursor a ser enviado na próxima requisição; no fim é `null`. Não extraia ou altere seu conteúdo.

Erros adicionais:

- `422 INVALID_CURSOR`: cursor malformado ou pertencente a outra execução;
- `422 VALIDATION_ERROR`: `limit` fora do intervalo;
- demais erros de autenticação/jurisdição iguais ao top 3.

### `GET /api/v1/manager/problems/{problem_id}`

**Status:** implementada, autenticada.

Finalidade: retornar o detalhe de um candidato pertencente ao ranking autorizado atual.

- Papel: `MANAGER`.
- Header: `Authorization: Bearer <access_token>`.
- Path: `problem_id` string obrigatória.
- Query/body: nenhum.
- Sucesso: `200 OK`, `ProblemDetailResponse`, com a mesma estrutura de
  `RankedProblemResponse`.

Erros:

- `404 PROBLEM_NOT_FOUND`: item ausente ou fora do ranking autorizado;
- `409 DIAGNOSTIC_NOT_READY`: não existe ranking pronto para detalhe;
- `409 JURISDICTION_NOT_CONFIRMED`;
- `401 INVALID_SESSION`, `403 FORBIDDEN` ou `503 SERVICE_UNAVAILABLE`.

## Questionário estruturado

O questionário é sempre vinculado ao snapshot do ranking e do problema selecionado. A resposta
possui exatamente cinco perguntas e cada pergunta possui exatamente três alternativas. O frontend
não pode adicionar, remover ou substituir perguntas/opções localmente.

Estados:

| Estado | Significado |
| --- | --- |
| `GENERATING` | Reserva interna em processamento; não é retornada como sucesso nesta versão síncrona |
| `READY` | Cinco perguntas disponíveis para resposta |
| `ANSWERED` | Cinco respostas válidas persistidas; geração do plano enfileirada |
| `FAILED` | Geração falhou com segurança; o erro HTTP não expõe conteúdo do provedor |

### `POST /api/v1/manager/problems/{problem_id}/questionnaire`

**Status:** implementada, autenticada, usa OpenAI somente no backend.

Finalidade: congelar o contexto autorizado do problema selecionado e gerar o questionário 5 × 3.
Uma repetição idempotente devolve o mesmo questionário e não chama novamente o modelo.

- Papel: `MANAGER`.
- Headers obrigatórios: `Authorization: Bearer <access_token>` e `Idempotency-Key`.
- Path: `problem_id`, obrigatoriamente o problema atualmente selecionado pelo gestor.
- Query/body: nenhum.
- Pré-condições: jurisdição confirmada, ranking atual `READY` e seleção humana persistida.
- Paginação/cursor: não se aplica.

Exemplo sintético:

```http
POST /api/v1/manager/problems/<problem_id>/questionnaire HTTP/1.1
Authorization: Bearer <access_token>
Idempotency-Key: questionnaire-create-0001
```

Sucesso: `200 OK`. Estrutura resumida (a resposta real sempre contém `q1` até `q5`, todas com três
opções):

```json
{
  "id": "<questionnaire_id>",
  "problem_id": "<problem_id>",
  "prioritization_run_id": "<run_id>",
  "status": "READY",
  "questions": [
    {
      "id": "q1",
      "text": "Pergunta contextual sintética?",
      "options": [
        {"id": "q1_a", "label": "Alternativa sintética A"},
        {"id": "q1_b", "label": "Alternativa sintética B"},
        {"id": "q1_c", "label": "Alternativa sintética C"}
      ]
    }
  ],
  "answers": [],
  "model": "gpt-5.6-terra",
  "prompt_version": "questionnaire-context-v1",
  "schema_version": "questionnaire-5x3-v1",
  "action_plan_id": "<action_plan_id>",
  "created_at": "<data-utc>",
  "answered_at": null
}
```

Erros específicos:

- `409 PROBLEM_SELECTION_REQUIRED`: o problema não é a seleção atual do gestor;
- `409 DIAGNOSTIC_NOT_READY` ou `JURISDICTION_NOT_CONFIRMED`;
- `409 QUESTIONNAIRE_GENERATION_IN_PROGRESS`;
- `409 QUESTIONNAIRE_CONTEXT_UNSAFE`: contexto requer revisão antes de ser enviado à IA;
- `409 IDEMPOTENCY_KEY_CONFLICT`;
- `503 QUESTIONNAIRE_GENERATION_UNAVAILABLE`: modelo indisponível ou duas saídas inválidas;
- erros globais `401`, `403`, `422` e `503`.

Segurança: o backend envia apenas o snapshot autorizado, sem credenciais ou dados do perfil. Usa
Structured Outputs, `store=false`, sem web search, file search ou ferramentas. A saída inválida
recebe no máximo uma tentativa de reparo. O frontend nunca chama a OpenAI nem recebe sua chave.

### `POST /api/v1/manager/questionnaires/{questionnaire_id}/answers`

**Status:** implementada, autenticada, determinística; não chama IA.

Finalidade: validar e persistir exatamente uma alternativa para cada uma das cinco perguntas.

- Papel: `MANAGER` proprietário do questionário.
- Headers obrigatórios: `Authorization: Bearer <access_token>`, `Content-Type: application/json` e
  `Idempotency-Key`.
- Path: `questionnaire_id`.
- Query/paginação/cursor: não se aplica.
- Corpo: exatamente cinco pares `question_id`/`option_id`, sem IDs repetidos.

```json
{
  "answers": [
    {"question_id": "q1", "option_id": "q1_a"},
    {"question_id": "q2", "option_id": "q2_b"},
    {"question_id": "q3", "option_id": "q3_c"},
    {"question_id": "q4", "option_id": "q4_a"},
    {"question_id": "q5", "option_id": "q5_b"}
  ]
}
```

Sucesso: `200 OK`, no mesmo formato de `QuestionnaireResponse`, com `status="ANSWERED"`, as cinco
respostas persistidas, `answered_at` preenchido e `action_plan_id`. A mesma operação enfileira a
geração uma única vez; ela não espera a inferência terminar.

Erros específicos:

- `404 QUESTIONNAIRE_NOT_FOUND`: ID, proprietário, setor ou jurisdição incompatível;
- `409 QUESTIONNAIRE_INVALID_STATE`;
- `409 IDEMPOTENCY_KEY_CONFLICT`;
- `422 QUESTIONNAIRE_ANSWER_INVALID`: pergunta/opção não pertence ao questionário;
- `422 VALIDATION_ERROR`: cardinalidade ou formato do corpo/header inválido;
- erros globais `401`, `403` e `503`.

Todas as respostas, inclusive erros, devolvem `X-Request-ID`; ele serve para suporte técnico e não
substitui a `Idempotency-Key`.

O frontend não deve buscar um problema apenas por ID guardado de outra jurisdição, setor ou
execução.

## Plano de ação e progresso

O plano usa o mesmo snapshot congelado do questionário e exatamente as cinco respostas. A IA
elabora apenas o rascunho estruturado. Estados, decisão do gestor, etapas concluídas e percentual
são calculados e validados pelo backend.

Estados atualmente observáveis:

| Estado | Comportamento do frontend |
| --- | --- |
| `QUESTIONNAIRE_PENDING` | Plano reservado; aguardar as cinco respostas |
| `GENERATING` | Job enfileirado/em execução; consultar novamente com backoff |
| `PLAN_REVIEW` | Mostrar o plano e exigir decisão humana |
| `REJECTED` | Encerrar a execução do plano rejeitado |
| `IN_PROGRESS` | Permitir concluir etapas individualmente |
| `AWAITING_EVIDENCE` | Todas as etapas concluídas; solicitar a declaração final |
| `COMPLETED_REPORTED` | Conclusão autodeclarada persistida; não significa impacto verificado |

`DRAFT`, `READY` e `ACCEPTED` são transições internas persistidas para auditoria, mas não são
estados de espera normais da API.

### `GET /api/v1/manager/action-plans/{action_plan_id}`

**Status:** implementada, autenticada.

Finalidade: consultar o job, o plano para revisão ou o progresso atual sem iniciar outra
inferência.

- Papel: `MANAGER` proprietário, com a mesma jurisdição e setor do snapshot.
- Header: `Authorization: Bearer <access_token>`.
- Path: `action_plan_id` retornado pelo questionário.
- Query/body/paginação/cursor: não se aplica.
- Sucesso: `200 OK`.

```json
{
  "id": "<action_plan_id>",
  "questionnaire_id": "<questionnaire_id>",
  "problem_id": "<problem_id>",
  "state": "PLAN_REVIEW",
  "job_id": "<job_id>",
  "job_status": "COMPLETED",
  "generation_error_code": null,
  "objective": "<objetivo_consultivo_sintetico>",
  "rationale": "<justificativa_sintetica>",
  "assumptions": ["<premissa_sintetica>"],
  "source_ids": ["<source_id>"],
  "disclaimer": "Sugestão consultiva; confirme a adequação antes da execução.",
  "steps": [
    {
      "id": "step_1",
      "order": 1,
      "title": "<titulo_sintetico>",
      "description": "<descricao_sintetica>",
      "suggested_responsible_role": "<papel_sugerido>",
      "relative_deadline": "<prazo_relativo>",
      "dependencies": [],
      "risks": ["<risco_sintetico>"],
      "resources": ["<recurso_sintetico>"],
      "execution_indicator": "<indicador_execucao>",
      "outcome_indicator": "<indicador_resultado>",
      "source_ids": ["<source_id>"],
      "completed": false,
      "completed_at": null
    }
  ],
  "completed_steps": 0,
  "total_steps": 1,
  "progress_percent": 0,
  "model": "gpt-5.6-terra",
  "prompt_version": "action-plan-context-v1",
  "schema_version": "action-plan-structured-v1",
  "review_comment": null,
  "resolution_id": null,
  "created_at": "<data-utc>",
  "updated_at": "<data-utc>"
}
```

Erros: `404 ACTION_PLAN_NOT_FOUND` para ID, proprietário, jurisdição ou setor incompatível;
`401 INVALID_SESSION`, `403 FORBIDDEN` e `503 SERVICE_UNAVAILABLE`.

Se `job_status="FAILED"`, `generation_error_code` contém somente código sanitizado. Não exibir
detalhe interno nem repetir automaticamente a geração: ainda não existe rota pública de retry.

### `POST /api/v1/manager/action-plans/{action_plan_id}/decision`

**Status:** implementada, autenticada e auditada.

Finalidade: aceitar ou rejeitar o rascunho quando `state="PLAN_REVIEW"`.

- Papel: `MANAGER` proprietário no mesmo escopo.
- Headers: `Authorization: Bearer <access_token>` e `Content-Type: application/json`.
- Path: `action_plan_id`.
- Query/paginação/cursor: não se aplica.
- Corpo:

```json
{"decision":"ACCEPT","review_comment":"<comentario_sintetico_opcional>"}
```

`decision` aceita `ACCEPT` ou `REJECT`; o comentário possui até 1.000 caracteres. Sucesso:
`200 OK` no formato `ActionPlanResponse`. Aceite retorna `IN_PROGRESS`; rejeição retorna
`REJECTED`.

Erros: `404 ACTION_PLAN_NOT_FOUND`, `409 ACTION_PLAN_INVALID_STATE`, `422 VALIDATION_ERROR` e os
erros globais de autenticação/disponibilidade. A decisão não chama a IA.

### `PATCH /api/v1/manager/action-plans/{action_plan_id}/steps/{step_id}`

**Status:** implementada, autenticada e determinística.

Finalidade: marcar uma etapa como concluída durante `IN_PROGRESS`.

- Papel: `MANAGER` proprietário no mesmo escopo.
- Headers: `Authorization: Bearer <access_token>` e `Content-Type: application/json`.
- Paths: `action_plan_id` e `step_id` (`step_1`, `step_2`, ...).
- Query/paginação/cursor: não se aplica.
- Corpo permitido: `{"completed":true}`. A reversão para `false` não existe nesta etapa.
- Sucesso: `200 OK` no formato `ActionPlanResponse`.

Repetir a conclusão da mesma etapa é idempotente. O backend calcula
`completed_steps / total_steps` por divisão inteira; ao concluir a última etapa, muda para
`AWAITING_EVIDENCE`.

Erros: `404 ACTION_PLAN_NOT_FOUND`, `404 ACTION_PLAN_STEP_NOT_FOUND`,
`409 ACTION_PLAN_INVALID_STATE`, `422 VALIDATION_ERROR` e os erros globais.

## Chatbot temporário

### `POST /api/v1/manager/action-plans/{action_plan_id}/chat/messages`

**Status:** implementada, autenticada, síncrona e idempotente.

Finalidade: enviar uma dúvida estritamente relacionada ao problema, questionário, respostas ou
plano autorizado. O chat está ativo somente enquanto o plano permanece em
`QUESTIONNAIRE_PENDING`, `GENERATING`, `READY`, `PLAN_REVIEW`, `ACCEPTED` ou `IN_PROGRESS`.

- Papel: `MANAGER` proprietário, com a mesma jurisdição e setor do snapshot.
- Headers obrigatórios: `Authorization: Bearer <access_token>`, `Content-Type: application/json` e
  `Idempotency-Key`.
- Path: `action_plan_id`.
- Query/paginação/cursor: não se aplica; ainda não existe endpoint HTTP de histórico.
- Corpo: uma mensagem de 1 a 2.000 caracteres.

```json
{"message":"Como devo interpretar a primeira etapa sugerida?"}
```

Sucesso: `200 OK`:

```json
{
  "session_id": "<chat_session_id>",
  "session_status": "ACTIVE",
  "remaining_turns": 29,
  "user_message": {
    "id": "<message_id>",
    "role": "USER",
    "content": "Como devo interpretar a primeira etapa sugerida?",
    "turn_status": "COMPLETED",
    "scope_status": "IN_SCOPE",
    "source_ids": [],
    "created_at": "<data-utc>"
  },
  "assistant_message": {
    "id": "<message_id>",
    "role": "ASSISTANT",
    "content": "<resposta_consultiva_sintetica>",
    "turn_status": "COMPLETED",
    "scope_status": "IN_SCOPE",
    "source_ids": ["<source_id>"],
    "created_at": "<data-utc>"
  }
}
```

`scope_status` pode ser `IN_SCOPE` ou `OUT_OF_SCOPE`. Para mensagens fora do domínio ou tentativas
de obter prompts/segredos, o backend retorna uma recusa fixa e não expõe a resposta livre do
modelo. Repetir a mesma entrada com a mesma `Idempotency-Key` retorna o turno persistido sem nova
inferência; reutilizar a chave com outra mensagem retorna `409 IDEMPOTENCY_KEY_CONFLICT`.

Erros específicos:

- `404 CHAT_NOT_FOUND`: plano, proprietário, jurisdição ou setor incompatível;
- `409 CHAT_CLOSED`: plano rejeitado, etapas concluídas ou resolução encerrada;
- `409 CHAT_RESPONSE_IN_PROGRESS`: a mesma mensagem ainda está sendo processada;
- `409 IDEMPOTENCY_KEY_CONFLICT`;
- `422 CHAT_MESSAGE_UNSAFE`: mensagem vazia após normalização, PII evidente ou URL;
- `429 CHAT_LIMIT_EXCEEDED`: limite configurado de turnos atingido;
- `503 CHAT_RESPONSE_UNAVAILABLE`: modelo indisponível ou saída inválida/insegura;
- erros globais `401`, `403`, `422` e `503`.

Segurança e custo:

- usa `gpt-5.6-luna`, `store=false`, Structured Outputs e nenhuma ferramenta;
- cada turno é stateless perante a OpenAI; o backend envia somente uma janela curta do histórico;
- mensagens são persistidas separadamente em `chat_messages`, sem arrays ilimitados;
- hashes de idempotência, `ai_run_id`, erros internos e identificador de segurança não aparecem na
  resposta HTTP;
- o backend calcula `remaining_turns`; o modelo não altera limite, estado ou progresso;
- `REJECTED` e `AWAITING_EVIDENCE` encerram a sessão no backend, mesmo que o componente ainda
  esteja visível no cliente.

## Resolução e relatório privado

A resolução registra uma declaração humana; não valida automaticamente documento, execução,
resultado ou impacto. O relatório é um rascunho privado produzido por job interno e nunca é
publicado por estas rotas.

### `POST /api/v1/manager/action-plans/{action_plan_id}/resolution`

**Status:** implementada, autenticada, assíncrona e idempotente.

Finalidade: confirmar a conclusão autodeclarada depois que todas as etapas levaram o plano a
`AWAITING_EVIDENCE`, persistir a referência informada e enfileirar o relatório consolidado.

- Papel: `MANAGER` proprietário, na mesma jurisdição e setor do snapshot.
- Headers obrigatórios: `Authorization: Bearer <access_token>`, `Content-Type: application/json` e
  `Idempotency-Key`.
- Path: `action_plan_id`.
- Query/paginação/cursor: não se aplica.
- Corpo:

```json
{
  "responsible_agency_name": "<orgao_publico_sintetico>",
  "completion_description": "<descricao_sintetica_da_acao_declarada>",
  "official_document_reference": "Processo-Sintetico-2026"
}
```

`official_document_reference` aceita identificador textual ou URL HTTPS pública. URLs com
credenciais, fragmento, porta diferente de 443, localhost, host interno ou IP não global são
rejeitadas. O backend não acessa a URL nem a considera prova.

Sucesso: `202 Accepted`. A resposta começa com `report_status="PENDING"`; repetir exatamente o
mesmo corpo e chave retorna a mesma resolução, sem novo job.

```json
{
  "id": "<resolution_id>",
  "action_plan_id": "<action_plan_id>",
  "problem_id": "<problem_id>",
  "responsible_agency_name": "<orgao_publico_sintetico>",
  "completion_description": "<descricao_sintetica_da_acao_declarada>",
  "official_document_reference": "Processo-Sintetico-2026",
  "official_reference_type": "IDENTIFIER",
  "report_status": "PENDING",
  "report": null,
  "report_disclaimer": "Rascunho privado; a declaração e a referência não foram verificadas.",
  "publication_status": "PRIVATE",
  "generation_error_code": null,
  "model": "gpt-5.6-terra",
  "prompt_version": "resolution-report-private-v1",
  "schema_version": "resolution-report-structured-v1",
  "reported_at": "<data-utc>",
  "updated_at": "<data-utc>"
}
```

Erros específicos: `404 ACTION_PLAN_NOT_FOUND`, `409 RESOLUTION_INVALID_STATE`,
`409 IDEMPOTENCY_KEY_CONFLICT`, `422 RESOLUTION_CONTENT_UNSAFE`, `422 VALIDATION_ERROR` e erros
globais. A confirmação altera o plano para `COMPLETED_REPORTED` e preenche `resolution_id`.

### `GET /api/v1/manager/action-plans/{action_plan_id}/resolution`

**Status:** implementada e autenticada.

Finalidade: consultar o job e, quando pronto, o relatório privado estruturado.

- Papel: `MANAGER` proprietário no mesmo escopo.
- Header: `Authorization: Bearer <access_token>`.
- Path: `action_plan_id`.
- Query/body/paginação/cursor: não se aplica.
- Sucesso: `200 OK` no mesmo formato acima.

Estados de `report_status`:

| Estado | Comportamento do frontend |
| --- | --- |
| `PENDING` | Consultar novamente com backoff |
| `RUNNING` | Manter indicador de processamento |
| `READY` | Exibir o rascunho junto ao disclaimer |
| `FAILED` | Exibir falha segura; não repetir automaticamente |

Quando `READY`, `report` contém `title`, `executive_summary`, `problem_context`,
`actions_reported`, `outcomes_reported`, `pending_verifications` e `source_ids`. Não contém chat
literal, hashes internos, `ai_run_ids` ou autorização de publicação. Erro: `404
RESOLUTION_NOT_FOUND`, além dos erros globais.

## Benchmarking de casos revisados

O benchmark só nasce de uma resolução com relatório `READY`, autorização explícita do gestor e
revisão administrativa. O caso permanece privado até ser aprovado. A IA classifica similaridade;
ela não aprova publicação, não escolhe o contato e não recebe o e-mail institucional.

### `POST /api/v1/manager/resolutions/{resolution_id}/benchmark`

**Status:** implementada e autenticada.

Finalidade: submeter uma resolução própria para revisão como caso de benchmark.

- Papel: `MANAGER` proprietário, com jurisdição confirmada e no mesmo setor/jurisdição do snapshot.
- Headers: `Authorization: Bearer <access_token>` e `Content-Type: application/json`.
- Path: `resolution_id`.
- Query/paginação/cursor: não se aplica.
- Corpo:

```json
{
  "publication_authorized": true,
  "contact_authorized": true,
  "institutional_contact_label": "<unidade_institucional>",
  "institutional_contact_email": "<email_institucional_autorizado>"
}
```

As duas autorizações devem ser literalmente `true`. O contato deve ser institucional e autorizado;
não enviar e-mail pessoal do perfil. Sucesso: `201 Created`, com `status="PENDING_REVIEW"`,
`marker_color="PURPLE"`, identificadores, contato institucional e datas. Erros específicos: `404
BENCHMARK_NOT_FOUND`, `409 BENCHMARK_INVALID_STATE`, `409 BENCHMARK_CONFLICT` e erros globais.

### `POST /api/v1/review/benchmark-cases/{case_id}/decision`

**Status:** implementada, autenticada e administrativa.

Finalidade: aprovar ou rejeitar publicação e oferta do contato previamente autorizados.

- Papel: `ADMIN`.
- Headers: `Authorization: Bearer <access_token>` e `Content-Type: application/json`.
- Path: `case_id`.
- Corpo: `{"decision":"APPROVE","review_comment":"<comentario_sintetico>"}`; `decision` aceita
  `APPROVE` ou `REJECT`.
- Sucesso: `200 OK`, com o caso atualizado e `reviewed_at`.
- Erros: `404 BENCHMARK_NOT_FOUND`, `403 FORBIDDEN` e erros globais.

A revisão humana é a única transição que torna um caso elegível. A IA não chama esta rota nem
altera o estado.

## Visão pública multi-regional

### `GET /api/v1/public/problems`

**Status:** implementada, pública e sanitizada.

Finalidade: fornecer ao mapa a visão nacional das regiões que já possuem ranking completo
`READY` e geometria territorial versionada. O gestor inicia no seu próprio contexto autenticado e
pode escolher **Ver Brasil** para carregar esses mesmos agregados públicos; o cidadão recebe a
visão nacional diretamente.

- Autenticação/headers/body: não se aplica.
- Query: `region_limit`, inteiro de 1 a 100, padrão 50.
- Paginação: limite de regiões; ainda não há cursor.
- Sucesso: `200 OK` com `regions[]` e `assessment_regions[]`. `regions` contém somente rankings
  `READY`, com setor, versão, contagens por faixa e top 3. `assessment_regions` contém a cobertura
  territorial pública da versão mais recente do CSV, com geometria oficial, contagem avaliada,
  denominador, cobertura e distribuição de maturidade.

Exemplo sintético:

```http
GET /api/v1/public/problems?region_limit=50
```

```json
{
  "regions": [],
  "assessment_regions": [
    {
      "id": "<codigo_ibge>",
      "region_name": "<regiao_publicada>",
      "region_type": "municipio",
      "state_code": "UF",
      "assessment_version": "<versao_da_avaliacao>",
      "data_import_id": "<importacao_versionada>",
      "geometry": {
        "centroid": {"type": "Point", "coordinates": [-49.5, -19.5]},
        "bounding_box": {"coordinates": [-50.0, -20.0, -49.0, -19.0]},
        "boundary": {"type": "Polygon", "coordinates": []},
        "source_id": "ibge-api-malhas-v3",
        "source_version": "ibge-malhas-v3-minima"
      },
      "item_count": 45,
      "evaluated_count": 43,
      "coverage": "0.9555555555555555555555555556",
      "maturity_counts": {
        "SEM_PROGRESSO": 10,
        "INICIAL": 15,
        "INTERMEDIARIO": 12,
        "AVANCADO": 6,
        "NAO_AVALIADO": 2
      }
    }
  ]
}
```

A geometria representa o território agregado, não a coordenada física de um problema. Regiões sem
geometria aprovada são omitidas. A distribuição de maturidade reproduz o CSV e não deve ser chamada
de prioridade. `regions[].items` reutiliza o top 3 persistido e não dispara nova classificação. A
resposta não contém comentários confidenciais, contato, dados do gestor ou histórico de IA.

### `GET /api/v1/public/benchmarks`

**Status:** implementada, pública e sanitizada.

Finalidade: listar casos aprovados que devem aparecer como pontos roxos.

- Autenticação/headers/body: não se aplica.
- Query: `limit`, inteiro de 1 a 200, padrão 100.
- Paginação: limite simples; ainda não há cursor.
- Sucesso: `200 OK` com `items[]`: `id`, `marker_color="PURPLE"`, resumo público genérico,
  cidade/UF, eixo, componente, item e `position` opcional.

`position`, quando disponível, é somente o centroide de uma geometria regional aprovada e
versionada associada ao problema original. Sem essa geometria, seu valor é `null` e o frontend não
deve inventar latitude/longitude. A resposta não contém e-mail, contato, solução, relatório,
conversa ou dados do gestor.

### `GET /api/v1/manager/problems/{problem_id}/benchmarks`

**Status:** implementada, autenticada e classificada por IA.

Finalidade: abrir o modal de casos semelhantes para um problema autorizado e mostrar somente os
contatos institucionais dos casos que a IA classificou como semelhantes.

- Papel: `MANAGER`, com propriedade do diagnóstico, jurisdição confirmada e setor compatível.
- Header: `Authorization: Bearer <access_token>`.
- Path: `problem_id`.
- Query: `limit`, inteiro de 1 a 50, padrão 20; limita resultados, não a revisão/publicação.
- Corpo/cursor: não se aplica.
- Sucesso: `200 OK` com `items[]`, contendo ponto roxo, localidade/setor, resumo público, contato
  institucional autorizado, `similarity_confidence`, `similarity_explanation`,
  `similarity_policy_version="ai-contextual-similarity-v1"` e `similarity_ai_run_id`.

O backend seleciona apenas candidatos aprovados/autorizados e exclui casos do próprio gestor. A
OpenAI `gpt-5.6-luna` recebe o problema e trechos estruturados sanitizados dos relatórios, sem
contato, e determina `similar=true/false`, confiança e justificativa. A saída é validada e
persistida em `ai_runs`; entradas idênticas reutilizam a execução. O backend apenas filtra os
`similar=true`, ordena por confiança e desempata por ID. Erros específicos: `404
BENCHMARK_NOT_FOUND` e `503 BENCHMARK_SIMILARITY_UNAVAILABLE`, além dos erros globais.

## Seleção humana

### `POST /api/v1/manager/prioritizations/{run_id}/selection`

**Status:** implementada, autenticada.

Finalidade: registrar ou substituir a escolha do gestor sem alterar o ranking compartilhado. É
permitido selecionar um problema fora do top 3.

- Papel: `MANAGER`.
- Headers: `Authorization: Bearer <access_token>` e `Content-Type: application/json`.
- Path: `run_id`, obrigatoriamente a execução autorizada atual.
- Corpo:

```json
{
  "problem_id": "<problem_id>",
  "selection_reason": "<justificativa_opcional_de_ate_1000_caracteres>"
}
```

Sucesso: `200 OK`:

```json
{
  "selection": {
    "id": "<selection_id>",
    "prioritization_run_id": "<run_id>",
    "problem_id": "<problem_id>",
    "manager_id": "<manager_id>",
    "selected_from_top_three": false,
    "selection_reason": "<justificativa_ou_null>",
    "selected_at": "<data-utc>"
  }
}
```

A seleção é um upsert por gestor e execução; repetir com outro problema substitui a escolha atual
desse gestor e gera novo evento de auditoria.

Erros:

- `404 PROBLEM_NOT_FOUND`: execução/problema fora do escopo autorizado;
- `409 DIAGNOSTIC_NOT_READY`;
- `409 JURISDICTION_NOT_CONFIRMED`;
- `422 VALIDATION_ERROR`;
- `401 INVALID_SESSION`, `403 FORBIDDEN` ou `503 SERVICE_UNAVAILABLE`.

## Fluxos recomendados para o frontend

### Autenticação

1. Chamar `POST /auth/login`.
2. Manter o access token somente no estado de execução sempre que possível.
3. Anexar `Authorization: Bearer` nas rotas protegidas.
4. Antes do vencimento, ou após um único `401`, serializar uma chamada a `POST /auth/refresh`.
5. Substituir access e refresh tokens de forma atômica.
6. Repetir a requisição original no máximo uma vez.
7. Se o refresh falhar, limpar o estado e voltar ao login.
8. No logout, chamar o backend e limpar os tokens localmente.

O backend atual entrega o refresh token no corpo e não oferece cookie `HttpOnly`. Evite
`localStorage` quando possível por causa de XSS. Persistência durável segura no navegador exige
uma decisão de produto e possível mudança contratual para cookie seguro; não presuma que já
existe.

### Confirmação de jurisdição

1. Cadastro retorna `jurisdiction_confirmed=false`.
2. Mostrar cidade/UF resolvidos para conferência humana.
3. Enviar `PATCH /manager/profile` com `{"jurisdiction_confirmed":true}`.
4. Se o CEP for alterado, repetir a conferência, pois o backend redefine o campo para `false`.
5. Só carregar diagnóstico após confirmação.

### Top 3 → detalhe → questionário → plano → chat → resolução

1. Chamar `GET /manager/problems/top` e `GET /manager/geospatial-context` após
   login/confirmação; mapa, cards e métricas devem usar a mesma versão retornada.
2. Se o status não for `READY`, renderizar o estado de pendência correspondente.
3. Se `READY`, destacar `items` e usar `recommended_problem_id` apenas como sugestão consultiva.
4. “Ver mais” chama `GET /manager/problems` e percorre `next_cursor`; não solicita nova análise.
5. O clique abre o detalhe por `GET /manager/problems/{problem_id}`.
6. A escolha chama `POST /manager/prioritizations/{run_id}/selection`, inclusive fora do top 3.
7. “Solicitar sugestão de resolução” chama `POST /manager/problems/{problem_id}/questionnaire`
   com uma `Idempotency-Key` nova e preservada até receber sucesso.
8. Renderizar somente quando `status=READY` e enviar as cinco respostas por
   `POST /manager/questionnaires/{questionnaire_id}/answers` com outra chave idempotente.
9. Desde que `action_plan_id` exista, o chat pode enviar dúvidas por
   `POST /manager/action-plans/{id}/chat/messages`, sempre com uma chave nova por turno.
10. Ler `action_plan_id` e consultar `GET /manager/action-plans/{id}` com backoff enquanto estiver
   `GENERATING`; `job_status=FAILED` exige mensagem segura e intervenção operacional.
11. Em `PLAN_REVIEW`, mostrar o disclaimer e enviar `ACCEPT` ou `REJECT` para `/decision`.
12. Em `IN_PROGRESS`, enviar `{"completed":true}` por etapa e usar exclusivamente
   `progress_percent` retornado pelo backend.
13. Em `REJECTED` ou `AWAITING_EVIDENCE`, ocultar o chat e não tentar reabri-lo.
14. Em `AWAITING_EVIDENCE`, coletar os três campos e chamar `POST /resolution` com chave estável.
15. Consultar `GET /resolution` com backoff enquanto o relatório estiver `PENDING` ou `RUNNING`.
16. Exibir relatório somente em `READY`, sempre com `report_disclaimer`; `PRIVATE` não autoriza
    publicação ou compartilhamento.
17. Se houver autorização institucional, submeter o caso a `/manager/resolutions/{id}/benchmark`;
    aguardar revisão antes de esperar sua presença na lista pública.
18. Ao abrir casos semelhantes, chamar `/manager/problems/{id}/benchmarks` e usar somente o contato
    institucional devolvido; não combinar esse dado com o perfil pessoal do gestor.
19. Não reordenar localmente por cor, texto ou confiança: a ordem do backend é definitiva para a
   versão retornada.

## Diagnóstico e OpenAI

### Assistente de leitura regional — implementado em 13/09/2026

`GET /api/v1/manager/assistant/context` exige gestor autenticado e jurisdição confirmada.
Retorna disponibilidade, cidade/UF, setor do gestor e os agregados públicos da importação mais
recente. `scope` distingue `MUNICIPAL`, `STATE`, `DISTRICT` e `UNAVAILABLE`. O recorte estadual é
um fallback explícito quando não há avaliação municipal. O setor não altera as contagens da base.

`POST /api/v1/manager/assistant/questions` aceita `{"question":"Como interpretar esta avaliação?"}`
(5–1500 caracteres). Retorna `answer`, `sources`, `ai_run_id`, `scope` e `cached`.
O serviço interpreta contagens de maturidade; não cria ranking, plano, caso publicado ou evidência.
Cada inferência registra modelo, versões, fontes, hash, tokens, latência e saída em `ai_runs`.
Perguntas iguais do mesmo usuário e contexto reutilizam a execução concluída. Há limite de vinte
novas consultas por hora e duas tentativas por entrada. Erros específicos: `ASSISTANT_BUSY` (409),
`ASSISTANT_INVALID_QUESTION` (422), `ASSISTANT_RATE_LIMITED` (429), `ASSISTANT_UNAVAILABLE` (503).

`GET /api/v1/auth/me` retorna o perfil atual da sessão. Use após restaurar o token para não
reapresentar jurisdição, setor ou papel antigos armazenados no navegador.

### Serviço de diagnóstico contextual

**Status:** interna, sem rota HTTP.

O backend possui adaptador server-side da OpenAI Responses API, schemas estruturados, guardrails e
persistência `ai_runs`. Hoje não há endpoint para iniciar uma inferência de ranking, consultar `ai_run` ou
acompanhar job. `GET /manager/problems/top` apenas retorna a execução persistida atual ou um estado
de pendência; não dispara a OpenAI nesta versão.

O frontend não deve:

- chamar a OpenAI diretamente;
- receber ou armazenar `OPENAI_API_KEY`;
- simular `ai_run` ou status de job;
- interpretar `PENDING_EVIDENCE` como processamento em andamento;
- prometer atualização automática até existir contrato de job/status.

## Rotas planejadas — não implementadas

Os caminhos abaixo aparecem somente nas instruções funcionais. Não estão no OpenAPI atual, não
possuem schemas aprovados e não devem ser chamados pelo frontend.

| Domínio | Caminho indicativo | Status atual |
| --- | --- | --- |
| Verificação de e-mail | `POST /api/v1/auth/verify-email` | Não implementada |
| Consulta direta de CEP | `GET /api/v1/locations/cep/{cep}` | Não implementada |
| Contestação | `POST /api/v1/manager/prioritizations/{id}/contest` | Não implementada |
| Detalhe público | `GET /api/v1/public/problems/{problem_id}` | Não implementada |
| Ações públicas | `GET /api/v1/public/actions` | Não implementada |
| Ouvidoria municipal | `GET /api/v1/public/municipalities/{id}/ombudsman` | Não implementada |
| Importação administrativa | `POST /api/v1/admin/data-imports` | Não implementada |
| Qualidade da importação | `GET /api/v1/admin/data-imports/{id}/quality` | Não implementada |

Não há rota planejada aprovada para job/status do diagnóstico OpenAI. Esse contrato deverá ser
definido e adicionado ao OpenAPI antes da integração do frontend.

## Validação deste mapa

O inventário implementado deve permanecer exatamente igual ao conjunto de operações do OpenAPI:

<!-- OPENAPI_OPERATIONS_START -->
```text
GET   /api/v1/health
GET   /api/v1/ready
GET   /api/v1/auth/me
GET   /api/v1/manager/assistant/context
POST  /api/v1/manager/assistant/questions
POST  /api/v1/auth/register
POST  /api/v1/auth/login
POST  /api/v1/auth/refresh
POST  /api/v1/auth/logout
PATCH /api/v1/manager/profile
GET   /api/v1/manager/geospatial-context
GET   /api/v1/manager/problems/top
GET   /api/v1/manager/problems
GET   /api/v1/manager/problems/{problem_id}
POST  /api/v1/manager/prioritizations/{run_id}/selection
POST  /api/v1/manager/problems/{problem_id}/questionnaire
POST  /api/v1/manager/questionnaires/{questionnaire_id}/answers
GET   /api/v1/manager/action-plans/{action_plan_id}
POST  /api/v1/manager/action-plans/{action_plan_id}/decision
PATCH /api/v1/manager/action-plans/{action_plan_id}/steps/{step_id}
POST  /api/v1/manager/action-plans/{action_plan_id}/chat/messages
POST  /api/v1/manager/action-plans/{action_plan_id}/resolution
GET   /api/v1/manager/action-plans/{action_plan_id}/resolution
POST  /api/v1/manager/resolutions/{resolution_id}/benchmark
POST  /api/v1/review/benchmark-cases/{case_id}/decision
GET   /api/v1/review/benchmark-cases
GET   /api/v1/review/benchmark-cases/{case_id}
GET   /api/v1/manager/problems/{problem_id}/benchmarks
GET   /api/v1/public/problems
GET   /api/v1/public/benchmarks
```
<!-- OPENAPI_OPERATIONS_END -->

Se uma rota for adicionada ou removida, atualize este documento e o teste de contrato na mesma
mudança.
