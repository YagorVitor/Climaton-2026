# ADR 0003 — integração OpenAI e rastreabilidade das sugestões

- Status: aceito para a fundação
- Data: 2026-08-22

## Contexto

O diagnóstico precisa de contextualização por IA, mas região-piloto, rubricas e fontes oficiais
complementares ainda não estão aprovadas. A IA não pode calcular a prioridade final, inventar
evidências ou receber dados pessoais do gestor.

## Decisão

- Integrar `gpt-5.6-terra` por adaptador próprio da Responses API, exclusivamente no backend.
- Exigir Structured Outputs com JSON Schema estrito e validação Pydantic posterior.
- Enviar somente problema, setor, jurisdição não pessoal, rubrica versionada e evidências
  explicitamente autorizadas; o conteúdo recuperado é sempre tratado como dado não confiável.
- Configurar `store=false` e não persistir chave, prompt integral, PII ou detalhes brutos de erro.
- Persistir em `ai_runs` finalidade, recurso, modelo, versões, fontes, hash da entrada, saída
  estruturada, tokens, latência, tentativas e código de erro sanitizado.
- Ligar cada critério de autoria `model` ao `ai_run` que o produziu.
- Rejeitar qualquer problema ou fonte retornada fora do contexto autorizado.
- Manter fórmula, faixas, desempate, ordenação, top 3 e recomendação exclusivamente no backend.
- Não disparar inferência automaticamente antes da aprovação e persistência das configurações
  metodológicas; a ausência de chave mantém a integração desativada com falha segura.

## Consequências

A integração pode ser testada integralmente com doubles sem consumir a API. A execução em segundo
plano e seu endpoint de status ficam para a próxima fatia, pois dependem da configuração aprovada
que identificará rubricas e fontes a serem recuperadas pelo worker.
