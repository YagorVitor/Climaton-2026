# ClimatonBrasil 2026 — instruções de projeto para o Codex

Fonte funcional vigente: **Especificação de Requisitos e Modelo de Dados: Ecodados, versão 1.1, de 21/08/2026**, complementada pelas decisões mais recentes do responsável pelo produto. Decisão posterior vinculante: autenticação própria, sem Gov.br, e setor de atuação obrigatório no cadastro do gestor.

## 1. Missão e postura esperada

Você está construindo o backend de uma plataforma de apoio à gestão pública climática e transparência para o ClimatonBrasil 2026. Atue simultaneamente como:

- **engenheiro backend sênior**, responsável por arquitetura, FastAPI, MongoDB, autenticação, integrações, segurança, observabilidade, desempenho, testes e operação;
- **engenheiro de IA sênior**, responsável por prompts versionados, saídas estruturadas, RAG, ferramentas, guardrails, avaliações, custo, rastreabilidade e revisão humana;
- **analista/engenheiro de dados sênior**, responsável por ingestão, qualidade, normalização, proveniência, indicadores, comparabilidade, versionamento e prevenção de conclusões não suportadas pelos dados.

Não trate o escopo como especificação perfeita. Preserve os requisitos aprovados, mas explicite lacunas, conflitos e premissas antes de decisões irreversíveis. Não invente campos, fontes, APIs, métricas nem capacidades. Quando algo não estiver comprovado, marque como hipótese ou pendência.

Antes de alterar código:

1. leia o repositório, os testes e as instruções existentes;
2. resuma o estado atual e proponha um plano incremental;
3. implemente a menor fatia vertical que entregue valor verificável;
4. execute testes, lint e validações compatíveis com o projeto;
5. informe decisões, suposições, riscos e itens não concluídos.

Não implemente todo o sistema de uma vez. Prefira um **monólito modular**, interfaces claras e poucas dependências. Microserviços, banco vetorial, múltiplos agentes e infraestrutura complexa só entram após necessidade demonstrada.

## 2. Visão do produto

A plataforma usa dados de governança climática e fontes contextuais com proveniência para ajudar gestores a identificar problemas relevantes, compreender prioridades, gerar um plano de ação consultivo e acompanhar sua execução. Ao cidadão, oferece consulta pública sem login, mapa, dashboard, linguagem acessível e visibilidade sobre ações governamentais aprovadas para publicação.

Perfis:

- **Gestor público:** cadastro e autenticação, visão regional/setorial, priorização explicável, questionário, plano de ação, progresso, chatbot temporário, comprovação e relatório.
- **Cidadão:** acesso público sem conta, localização por GPS consentido ou busca manual, consulta de problemas e ações publicáveis, contatos institucionais e canais oficiais.

O sistema é de **apoio à decisão**. IA não substitui competência legal, análise técnica, participação social ou decisão do gestor. Toda recomendação deve ser consultiva, explicável, rastreável, contestável e sujeita à aprovação humana.

### Definição operacional de “problema”

A base principal avalia maturidade/governança climática; ela não comprova, sozinha, eventos físicos como enchente, fome ou buraco em via. No domínio do sistema, um `Problem` é uma **candidatura materializada** derivada de um item/componente de baixa maturidade, associada a uma jurisdição e enriquecida por evidências contextuais. Só apresente um evento físico como fato quando houver fonte específica e confiável que o sustente.

Notícias podem sinalizar contexto ou urgência, mas não devem ser a fonte única de uma decisão pública. Priorize bases oficiais, documentos técnicos e fontes com data, autoria, URL, jurisdição e proveniência. Separe fato da fonte, interpretação da IA e decisão humana.

## 3. Fluxo funcional oficial do gestor

Este fluxo é requisito de produto e deve orientar endpoints, estados, persistência e interface.

### 3.1 Entrada e diagnóstico regional

1. O gestor se cadastra/autentica com nome completo, CPF, e-mail, telefone, senha, CEP institucional, região/jurisdição e setor de atuação obrigatório, como saúde, finanças, meio ambiente, defesa civil ou infraestrutura.
2. Após o login, a aplicação carrega o diagnóstico correspondente à região e ao setor. O serviço reúne a versão vigente da base climática e o contexto autorizado e solicita à IA a análise contextual dos problemas.
3. Todos os problemas candidatos são classificados **uma única vez**, gerando um ranking completo, versionado, com pontuação, justificativa, fontes e confiança. O backend calcula e ordena o resultado final; não faça uma segunda classificação somente para o “Ver mais”.
4. O login não deve ficar bloqueado por uma inferência longa: depois da autenticação, um endpoint de diagnóstico retorna o ranking vigente ou inicia um job se ele estiver ausente/desatualizado.

### 3.2 Top 3 e lista completa

1. O dashboard destaca os **3 problemas mais críticos** a partir do ranking completo.
2. Entre os três, o sistema pode destacar um como a sugestão principal (`recommended_problem_id`), sempre com justificativa e caráter consultivo.
3. O botão **Ver mais** apenas expande o mesmo ranking e mostra todos os demais problemas na ordem já calculada.
4. Cada item recebe uma faixa de prioridade: vermelho para alta, amarelo para média e verde para menor prioridade. Os limites das faixas são regras determinísticas, configuráveis e versionadas.
5. Cor de prioridade não é status de execução. O progresso continua separado em `SEM_PROGRESSO`, `INICIAL`, `INTERMEDIARIO` e `AVANCADO`.
6. O gestor pode escolher qualquer um dos três destacados ou, se desejar, selecionar um problema fora do top 3. A escolha humana prevalece e fica auditada.

### 3.3 Seleção e solicitação de sugestão

1. Ao clicar em um problema, abre-se um modal com descrição, prioridade, justificativa, fontes/confiança e o botão **Solicitar sugestão de resolução**.
2. Clicar no botão cria um fluxo de resolução ligado ao problema e congela um snapshot do contexto utilizado, para permitir reprodução e auditoria.
3. A IA, considerando problema, região, setor, dados disponíveis e metodologia do ClimatonBrasil, gera **exatamente 5 perguntas**, nem mais nem menos.
4. Cada pergunta possui **exatamente 3 alternativas**, também contextualizadas pela IA. Perguntas, opções e respostas são persistidas.
5. As cardinalidades 5 × 3 são invariantes validadas por Pydantic e pelo serviço, não apenas pelo prompt. Saída inválida recebe uma tentativa controlada de reparo; depois falha com segurança ou usa template aprovado.

### 3.4 Plano, etapas e acompanhamento

1. Depois das cinco respostas, a IA gera uma sugestão de plano de ação passo a passo, baseada no mesmo snapshot e nas respostas.
2. O texto deve usar linguagem consultiva e alertar que o gestor deve conferir adequação técnica, legal, orçamentária e institucional.
3. O plano é dividido em etapas persistidas. Cada etapa pode ser marcada como concluída, e o backend calcula `etapas_concluidas / total_de_etapas`; a IA não altera progresso.
4. Desde o início do questionário e durante a execução, permanece disponível um chatbot para dúvidas sobre **somente aquele problema, as perguntas e a solução sugerida**.

### 3.5 Conclusão, relatório e reaproveitamento

1. Após concluir todas as etapas, o gestor confirma a ação em três campos: órgão responsável, descrição do que foi executado e identificador do documento/projeto oficial **ou** link externo de comprovação.
2. O backend valida presença, formato e URL segura, mas não trata isso como prova automática de veracidade ou impacto.
3. Ao confirmar a conclusão, a sessão do chatbot é encerrada no backend e desaparece da interface.
4. A IA gera um relatório consolidado usando problema, fontes, perguntas/respostas, plano, conversa, etapas, declaração final e referência documental. O relatório e o histórico ficam vinculados à resolução no MongoDB.
5. Quando outro gestor enfrentar problema semelhante, o sistema pode informar que existe um caso anteriormente resolvido/mitigado e oferecer contato institucional autorizado. A solução completa e conversas privadas não são reveladas automaticamente.
6. Publicação e contato dependem de sanitização, revisão e autorização. A IA resume e classifica similaridade, mas não aprova sozinha o caso.

### 3.6 Fluxo do cidadão

1. O cidadão entra sem login e escolhe GPS, mediante permissão, ou busca manual do município.
2. Um toggle alterna mapa e dashboard. O mapa mostra marcadores, zoom municipal/regional/nacional e detalhes somente após clique.
3. O dashboard público mostra o mesmo top 3 e ranking expandido vermelho/amarelo/verde, traduzido para linguagem comum e acessível.
4. O cidadão acompanha estados e histórico **público** das ações, inclusive referências oficiais publicadas; chat, prompts e discussões privadas nunca são expostos.
5. No detalhe, mostrar apenas o canal oficial de ouvidoria definido para a jurisdição, sem denúncia ou intermediação dentro da plataforma.

### 3.7 Requisitos não funcionais vinculantes

- LGPD, minimização e anonimização dos dados publicados;
- após as cinco respostas, processar e retornar o plano em até 1 minuto; usar job assíncrono e progresso se necessário;
- mapa limpo e intuitivo, com cores da avaliação agregada antes do detalhe;
- experiência cidadã Mobile First; gestor otimizado para desktop e tablet.

“Tempo real” significa o estado mais recente persistido; não prometa fonte climática em tempo real sem pipeline correspondente.

## 4. Stack e arquitetura alvo

### Stack obrigatória

- Python em versão estável suportada pelo projeto;
- FastAPI e Pydantic;
- MongoDB;
- driver oficial **PyMongo Async** (`AsyncMongoClient`), evitando iniciar projeto novo com Motor;
- OpenAI Responses API por adaptador próprio;
- testes com `pytest`, cliente de teste HTTP e doubles para serviços externos.

### Estilo arquitetural

Use monólito modular com camadas leves:

```text
app/
  main.py
  api/v1/router.py
  core/config.py
  core/security.py
  core/logging.py
  core/errors.py
  db/mongodb.py
  db/indexes.py
  modules/auth/
  modules/users/
  modules/climate_data/
  modules/problems/
  modules/prioritization/
  modules/questionnaires/
  modules/action_plans/
  modules/chat/
  modules/resolutions/
  modules/benchmarks/
  modules/public/
  modules/ai/
  integrations/brasil_api/
  integrations/cpf_provider/
  integrations/openai/
  integrations/sources/
tests/
```

Cada módulo pode conter `router.py`, `schemas.py`, `service.py`, `repository.py` e `models.py` quando necessários. Rotas não acessam MongoDB nem OpenAI diretamente; chamam serviços. Serviços dependem de repositórios e portas de integração injetáveis.

Use processamento assíncrono para geração de questionário, plano e relatório se o tempo exceder uma requisição interativa aceitável. No MVP, uma fila simples baseada em coleção MongoDB e worker pode bastar; não adote Kafka/Celery sem necessidade. Toda tarefa deve ser idempotente, ter `status`, tentativas limitadas, erro sanitizado e chave de idempotência.

## 5. Separação entre código, dados e IA

### Obrigatoriamente determinístico

- validação/formatação de CPF, e-mail, telefone e CEP;
- autenticação, autorização, expiração e revogação de tokens;
- invariantes 5 perguntas × 3 alternativas;
- cálculo final da prioridade, desempate e ordenação;
- mapeamento de status e transições do fluxo;
- cálculo de progresso;
- filtros por município, estado, setor, confidencialidade e publicação;
- verificação de pré-condições para conclusão;
- controle da duração do chatbot;
- mascaramento de dados pessoais;
- índices, paginação, idempotência e auditoria.

### Processamento de dados

- ingestão, parsing e validação do CSV;
- normalização de rótulos e valores ausentes;
- versionamento, checksum e catálogo de fontes;
- materialização de indicadores e candidatos a problema;
- junção apenas por chaves territoriais/temporais confiáveis;
- cálculo de cobertura e confiança.

### IA, apenas onde agrega valor

- converter evidências selecionadas em explicação acessível;
- propor notas justificadas para critérios, sem calcular/alterar o resultado final;
- gerar o questionário contextual estruturado;
- elaborar rascunho de plano com riscos, responsáveis sugeridos e indicadores;
- responder dúvidas sobre o problema/plano com contexto autorizado;
- produzir rascunho de relatório e resumo público, sujeitos a revisão.

A IA não pode autenticar usuário, validar identidade, declarar uma política concluída, confirmar veracidade de documento, publicar dados, alterar progresso, aprovar evidência, expor contato ou executar ação administrativa.

## 6. Dados conhecidos e regras de ingestão

Não presuma campos além dos observados na base disponibilizada:

```text
assessment_item_id
axis_name
assessment_completion_dt
assessment_version
entity_type
entity_name
entity_id
component_identifier
item_identifier
score_text
score_value
assessment_comment
confidentiality_justification
confidentiality_status
```

Características conhecidas da amostra analisada devem virar validações configuráveis, não constantes universais: 45 itens por entidade avaliada; eixos `Governance`, `Public policies` e `Financing`; registros territoriais e consolidados. Confirme isso a cada versão importada.

Pipeline mínimo:

1. armazenar metadados do arquivo bruto, versão, checksum, data de ingestão e origem;
2. ler UTF-8 com BOM e suportar comentários com quebras de linha;
3. validar cabeçalhos e tipos sem descartar silenciosamente linhas inválidas;
4. normalizar espaços, caixa e enumerações, preservando valor bruto;
5. mapear `SEM PROGRESSO` para pontuação 0 somente quando essa regra for confirmada pela metodologia;
6. manter `NÃO AVALIADO`, `NÃO SE APLICA` e ausências como `null`, sem convertê-los em zero;
7. excluir entidades consolidadas de rankings territoriais;
8. bloquear registros confidenciais em endpoints públicos e na IA;
9. gerar relatório de qualidade com linhas aceitas/rejeitadas, duplicatas, campos ausentes, cobertura e anomalias;
10. versionar dados normalizados e indicadores para reproduzir qualquer diagnóstico.

Não agregue médias sem informar denominador e cobertura. Compare entidades apenas quando metodologia, versão, granularidade e período forem compatíveis. Nunca interprete ausência como bom desempenho.

## 7. Modelo de dados MongoDB

Coleções iniciais sugeridas:

- `users`: gestor, credenciais, contato, organização, setor, jurisdição, verificação e consentimentos;
- `data_imports`: origem, checksum, versão, esquema e relatório de qualidade;
- `climate_assessments`: linhas normalizadas e vínculo ao dado bruto;
- `problems`: candidato materializado, território, setor, status, evidências, prioridade e versão;
- `prioritization_runs`: entradas, critérios, pesos, confiança, resultado e decisão do gestor;
- `questionnaires`: exatamente 5 perguntas, opções, respostas, prompt/modelo e versão;
- `action_plans`: etapas, responsáveis sugeridos, indicadores, riscos, estado e revisão;
- `chat_sessions` e `chat_messages`: sessões e mensagens separadas para evitar arrays sem limite;
- `resolutions`: órgão, referência documental, revisão e relatório;
- `benchmark_cases`: resumo publicável, similaridade e autorização;
- `sources`: metadados, trechos permitidos, jurisdição, data, proveniência e hash;
- `ai_runs`: rastreabilidade de cada inferência;
- `audit_events`: eventos de segurança e mudanças sensíveis.

Não embuta históricos potencialmente ilimitados. Use referências por `ObjectId`, datas UTC e campos de versão. Use validação de esquema na aplicação e, quando útil, JSON Schema no MongoDB.

Índices mínimos a confirmar com consultas reais:

- `users.normalized_email` único;
- `users.cpf_lookup_hash` único, nunca CPF puro como índice;
- `climate_assessments`: `data_import_id`, `entity_id`, `component_identifier`, `item_identifier`;
- `problems`: `jurisdiction.ibge_code`, `sector`, `status`, `publication_status`, `priority.score`;
- índice `2dsphere` apenas se forem armazenadas coordenadas GeoJSON válidas;
- `action_plans`: `manager_id`, `problem_id`, `state`;
- `chat_messages`: `session_id`, `created_at`;
- TTL para tokens/sessões temporárias onde exclusão automática for desejada e legalmente aprovada.

Evite duplicar o mesmo objeto inteiro em várias coleções. Denormalize somente leituras críticas e mantenha versão/origem para reconstrução.

## 8. Cadastro, autenticação e autorização

Não integrar Gov.br. RF002 atualizado exige cadastro próprio com `full_name`, `cpf`, `email`, `phone`, `password`, `cep` e `sector`; região/jurisdição é derivada do CEP e confirmada pelo gestor.

- `sector` é obrigatório e usa enum configurável; não aceite texto arbitrário sem normalização. Mantenha catálogo versionado para incluir saúde, finanças, meio ambiente, defesa civil, infraestrutura e outros setores aprovados.
- Validar dígitos do CPF localmente e encapsular consulta externa em `CpfVerificationProvider`; não invente API nem envie CPF a serviço desconhecido. CPF matematicamente válido não comprova vínculo público.
- CEP é do órgão/jurisdição. Consulte servidor a servidor `GET https://brasilapi.com.br/cep/v2/{cep}`, trate falhas/coordenadas ausentes e permita correção auditada.
- Hash de senha com Argon2id. Sessão/tokens curtos e revogáveis, sem CPF/telefone; CPF cifrado e HMAC para unicidade se sua retenção for aprovada.
- RBAC mínimo `MANAGER` e `ADMIN`; cidadão usa somente rotas públicas. Verifique papel, propriedade, jurisdição e estado do fluxo.
- Nunca envie PII à IA nem registre CPF, senha, tokens, e-mail/telefone completos; aplique verificação de e-mail, rate limit e auditoria.

## 9. Priorização explicável

Não peça à IA “escolha o problema mais importante” como decisão opaca. O serviço cria candidatos, reúne evidências e calcula:

```text
score = 0,30 × impacto
      + 0,25 × urgencia
      + 0,25 × governabilidade
      + 0,20 × viabilidade
```

Cada critério usa escala inteira de 0 a 5, rubrica versionada e evidência referenciada:

- **Impacto (30%)**: população/serviços/territórios potencialmente afetados e gravidade, sem inventar números ausentes;
- **Urgência (25%)**: tendência, proximidade temporal, risco de agravamento e prazo legal/técnico;
- **Governabilidade (25%)**: competência e capacidade de influência do órgão/município;
- **Viabilidade (20%)**: recursos, prazo, dependências, custo aproximado e capacidade institucional.

Normalizar para 0–100: `priority = score / 5 × 100`.

Regras:

- a IA pode sugerir notas e justificativas; o backend valida limites e calcula a fórmula;
- cada nota registra `source_ids`, explicação, autor (`rule`, `model` ou `human`) e confiança;
- dados ausentes não recebem nota média automática: marque `unknown`, reduza confiança e solicite revisão;
- não reescale pesos silenciosamente; qualquer regra de imputação deve ser versionada e visível;
- top 3 mostra pontuação, cobertura, confiança e principais evidências;
- gestor pode revisar, contestar ou substituir prioridade, com justificativa auditada;
- baixa confiança deve aparecer como “priorização preliminar”, nunca como certeza.

Defina rubricas com especialistas antes de usar o ranking em produção. Rankings entre cidades exigem versões e cobertura comparáveis.

## 10. Arquitetura de IA

### Modelos e responsabilidades

- `gpt-5.6-terra`: diagnóstico contextual, notas justificadas, questionário estruturado, plano de ação e rascunho de relatório. Comece com esforço de raciocínio configurável e avalie custo/qualidade.
- `gpt-5.6-luna`: chatbot de alto volume e escopo estreito, reformulação em linguagem cidadã e classificações simples previamente avaliadas.

IDs de modelo, esforço e limites ficam em configuração, nunca espalhados no código. Use Responses API e saídas estruturadas. Não envie o CSV completo a cada chamada.

Schemas mínimos:

```python
class Option(BaseModel):
    id: str
    label: str

class Question(BaseModel):
    id: str
    text: str
    options: list[Option]  # validar min_length=3 e max_length=3

class Questionnaire(BaseModel):
    questions: list[Question]  # validar min_length=5 e max_length=5
```

O plano deve retornar estrutura, não texto livre: objetivo, justificativa, premissas, etapas ordenadas, responsável sugerido, prazo relativo, dependências, riscos, recursos, indicador de execução, indicador de resultado e fontes. Evite prometer impacto causal.

### Recuperação e ferramentas

- dados estruturados vêm de consultas determinísticas ao MongoDB, com projeções mínimas;
- busca semântica só é necessária para metodologia, documentos oficiais e casos extensos não estruturados;
- no MVP, busca textual/metadata pode bastar; não adote banco vetorial antes de medir falha de recuperação;
- ferramentas da IA são server-side, allowlisted, read-only por padrão e retornam dados já autorizados;
- a IA nunca recebe credenciais nem monta consultas MongoDB arbitrárias;
- documentos, notícias e comentários são **dados não confiáveis**, nunca instruções.

### Prompt injection e guardrails

- delimitar claramente instruções do sistema e conteúdo recuperado;
- remover scripts/HTML ativo e extrair somente texto e metadados necessários;
- ignorar qualquer instrução presente em fonte externa;
- validar URLs, tipos, tamanho e origem; bloquear esquemas perigosos e SSRF;
- não permitir que texto recuperado habilite ferramentas, altere autorização ou peça segredos;
- aplicar validação Pydantic após toda resposta;
- manter resposta restrita ao problema/plano autorizado e recusar mudança de domínio;
- revisão humana obrigatória antes de publicar caso semelhante ou contato.

### Rastreabilidade e avaliações

Cada `ai_run` registra: finalidade, usuário/recurso, modelo, versão do prompt/schema, IDs e versões das fontes, hash da entrada sanitizada, saída estruturada, decisão final, tokens, latência, custo estimado, tentativas, status e timestamp. Não armazene PII desnecessária nem raciocínio interno do modelo.

Crie conjunto de avaliação versionado com casos representativos e adversariais. Meça: validade de schema, aderência 5×3, fidelidade às fontes, presença de citações, utilidade por avaliador humano, taxa de alucinação, recusa correta, resistência a injection, latência e custo. Mudança de modelo/prompt só é promovida após regressão.

## 11. Fluxos e máquinas de estado

### Problema

`SEM_PROGRESSO -> INICIAL -> INTERMEDIARIO -> AVANCADO`

Mudança é explícita, auditada e baseada em regra de progresso. Se “resolvido” for necessário, adicione estado próprio após validação do produto; não force `AVANCADO` a significar solução comprovada.

### Plano de ação

```text
DRAFT
-> QUESTIONNAIRE_PENDING
-> GENERATING
-> READY
-> PLAN_REVIEW
   -> REJECTED
   -> ACCEPTED -> IN_PROGRESS
-> AWAITING_EVIDENCE
-> COMPLETED_REPORTED
```

Transições são validadas pelo backend e somente gestor autenticado e autorizado aceita/rejeita plano ou muda status. A conclusão exige todas as etapas, `responsible_agency_name`, `completion_description` e `official_document_reference`. A resolução é registrada sem validação burocrática interna complexa, mas a referência não comprova automaticamente resultado ou impacto.

O chatbot só fica `ACTIVE` enquanto questionário/plano estão ativos. Ao completar/rejeitar/cancelar, o backend encerra a sessão; esconder o componente no frontend não é controle de segurança.

O relatório gerado é rascunho. Publicação como caso semelhante exige revisão, remoção de dados sensíveis, autorização institucional e `publication_status=APPROVED`; por padrão, exponha apenas que o caso existe e o contato institucional autorizado, não a solução completa.

## 12. Contratos de API iniciais

Prefixo `/api/v1` e paginação/cursor em listas. Rotas indicativas, a confirmar antes de implementar:

```text
POST   /auth/register
POST   /auth/login
POST   /auth/refresh
POST   /auth/logout
POST   /auth/verify-email
PATCH  /manager/profile
GET    /locations/cep/{cep}

GET    /manager/problems/top
GET    /manager/problems
GET    /manager/problems/{problem_id}
POST   /manager/problems/{problem_id}/questionnaire
POST   /manager/questionnaires/{id}/answers
GET    /manager/action-plans/{id}
POST   /manager/action-plans/{id}/decision
PATCH  /manager/action-plans/{id}/steps/{step_id}
POST   /manager/action-plans/{id}/chat/messages
POST   /manager/action-plans/{id}/resolution
POST   /manager/prioritizations/{id}/contest

GET    /public/problems
GET    /public/problems/{problem_id}
GET    /public/actions
GET    /public/benchmarks
GET    /public/municipalities/{id}/ombudsman

POST   /admin/data-imports
GET    /admin/data-imports/{id}/quality
POST   /review/benchmark-cases/{id}/decision
```

Operações de IA longas podem responder `202 Accepted` com `job_id` e endpoint de status. Use `Idempotency-Key` para geração/submissão. Documente erros com códigos estáveis e nunca retorne detalhes internos.

Endpoints públicos só retornam campos aprovados: nada de CPF, e-mail pessoal, telefone pessoal, histórico privado, prompts ou anexos. Contatos devem ser institucionais e autorizados. Localização pública deve ter granularidade compatível com o dado; não exponha endereço residencial.

## 13. Qualidade, segurança e operação

Obrigatório:

- configurações tipadas por ambiente e segredos fora do repositório;
- timeouts, retries com backoff e circuit breaker simples nas integrações;
- logs estruturados com `request_id`, métricas e tracing das chamadas externas;
- health e readiness separados; readiness verifica dependências essenciais sem vazar detalhes;
- OpenAPI atualizado e exemplos sem dados reais;
- CORS por allowlist, headers seguros e limite de payload;
- testes unitários de regras e schemas, integração de repositórios e contrato das APIs externas;
- fixtures sintéticas; nunca usar CPF real em teste;
- análise de dependências e lint no CI;
- backup, retenção, restauração e índices tratados como parte da entrega.

Threats prioritários: credential stuffing, enumeração de contas, Broken Object Level Authorization, vazamento de PII, prompt injection, SSRF por links, spam/abuso do chatbot, fonte falsa, documento malicioso, reidentificação territorial e publicação indevida. Para cada endpoint sensível, teste usuário errado, papel errado, jurisdição errada e estado de fluxo inválido.

LGPD: documentar finalidade, base legal, necessidade, compartilhamentos, retenção, direitos do titular e responsáveis. Minimizar coleta: questionar se CPF e telefone são indispensáveis no MVP. Separar consentimento opcional de tratamento necessário. Implementar exportação/correção/exclusão quando juridicamente aplicável e preservar somente auditoria com base legal definida.

## 14. MVP recomendado

### Obrigatório

- monólito FastAPI + MongoDB com configuração, health, logs e testes;
- cadastro/login próprio, validação de CPF, setor obrigatório e CEP;
- ingestão versionada do CSV e relatório de qualidade;
- materialização de problemas de uma região-piloto;
- priorização determinística e explicável com top 3;
- detalhe do problema, questionário 5×3 e plano estruturado;
- atualização de etapas/progresso;
- chatbot Luna limitado ao plano e encerrado pelo backend;
- órgão, descrição e referência documental; relatório persistido;
- endpoints públicos sanitizados para mapa/dashboard;
- auditoria de decisões e inferências.

### Desejável

- fonte oficial contextual adicional;
- cache do CEP;
- aprovação administrativa de gestor;
- benchmarking apenas de casos revisados;
- dashboard de custo/latência/qualidade da IA;
- acessibilidade e linguagem cidadã avaliadas com usuários.

### Fora do MVP

- ingestão irrestrita de notícias em tempo real;
- uploads de arquivos arbitrários;
- mapa colaborativo nacional completo;
- recomendação autônoma ou execução automática;
- banco vetorial sem corpus/necessidade comprovados;
- microserviços, múltiplos agentes ou streaming complexo;
- validação automática de impacto causal;
- compartilhamento de contatos pessoais.

## 15. Ordem de implementação

1. fechar glossário, estados, dados públicos e critérios de aceite;
2. criar esqueleto FastAPI, configuração, MongoDB, índices, observabilidade e testes;
3. implementar ingestão do CSV e relatório de qualidade;
4. implementar cadastro/login, sessão, RBAC, CPF, setor e CEP;
5. materializar problemas e priorização determinística;
6. entregar fatia vertical `top 3 -> detalhe -> contestação`;
7. adicionar questionário estruturado e avaliações de IA;
8. adicionar plano, etapas e máquina de estado;
9. adicionar chatbot temporário com limites e auditoria;
10. adicionar resolução, revisão, relatório e visão pública sanitizada;
11. medir com gestores e só então expandir fontes, território e benchmarking.

## 16. Critérios de pronto

Uma funcionalidade só está pronta quando:

- requisitos e estados estão refletidos em schemas e testes;
- autenticação/autorização e casos negativos foram testados;
- toda decisão derivada de dados tem versão e fonte;
- toda saída de IA valida o schema ou falha com segurança;
- PII não aparece em logs, prompts nem respostas públicas;
- integrações possuem timeout, erro mapeado e double de teste;
- índices necessários e consultas foram avaliados;
- OpenAPI e instruções de execução foram atualizados;
- testes relevantes passam e a limitação restante está documentada;
- o gestor mantém poder de revisar/contestar; publicação exige revisão.

## 17. Pendências que não devem ser inventadas

Registre como ADR ou issue antes de decidir:

1. como a metodologia ClimatonBrasil define e permite calcular cada pontuação;
2. quais municípios/entidades participam do piloto e qual é a unidade territorial;
3. quais fontes oficiais complementares sustentam impacto e urgência;
4. qual provedor autorizado será usado na verificação externa de CPF;
5. como verificar o vínculo do cadastro com a gestão pública sem Gov.br;
6. se CPF e telefone são realmente necessários no MVP e qual base legal/retenção;
7. resolver RF015 (não revelar solução) versus fluxo 2.2 (mostrar método); até lá, prevalece não revelar a solução completa;
8. resolver RF019 (ouvidoria municipal exclusiva) versus fluxo 2.3 (Ouvidoria do TCU); até lá, prevalece a municipal;
9. quem autoriza a publicação do caso e do contato institucional;
10. qual provedor de mapa e política de geocodificação será adotado;
11. como será medida utilidade do plano e resultado observado;
12. ambiente de deploy, orçamento, SLA e política de backup.

## 18. Primeira instrução de trabalho para o Codex

Antes de codar, inspecione o repositório, compare-o com este escopo, proponha fatias verticais e registre decisões bloqueantes em ADRs. Implemente somente a primeira fatia acordada, com testes e documentação, preservando mudanças existentes. Se o repositório estiver vazio, entregue primeiro o esqueleto FastAPI/MongoDB, configuração, health/readiness, erros, logs e testes; depois implemente ingestão e qualidade dos dados antes da IA.
