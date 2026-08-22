# ADR 0002 — diagnóstico pendente de metodologia e configuração territorial

- Status: aceito provisoriamente
- Data: 2026-08-22

## Contexto

Não estão aprovados a região-piloto, a equivalência entre o CEP institucional e o `entity_id` da
base climática, as rubricas dos quatro critérios, as fontes oficiais complementares nem os limites
das faixas de prioridade. O CSV também não contém associação entre item e setor de atuação.

## Decisão

- Materializar candidatos somente por `data_import_id` e `entity_id` explicitamente informados,
  com versão do mapeamento territorial e das classificações consideradas de baixa maturidade.
- Não materializar registros consolidados, confidenciais, não avaliados ou não aplicáveis.
- Criar execuções sem metodologia aprovada como `PENDING_METHODOLOGY` e execuções com evidências
  incompletas como `PENDING_EVIDENCE`. Nenhum desses estados expõe top 3, cor ou pontuação.
- Calcular o ranking somente quando todos os candidatos possuírem os quatro critérios, cada um com
  nota inteira de 0–5, explicação, autoria, confiança e fontes referenciadas.
- Usar exclusivamente os pesos vinculantes 30/25/25/20. Dados ausentes não são imputados e pesos
  não são reescalados.
- Exigir limites vermelho/amarelo/verde e versão explícitos. A confiança agregada usa o menor valor
  entre os quatro critérios como regra conservadora `minimum-confidence-v1`.
- Ordenar uma única vez por pontuação decrescente e `problem_id` crescente como desempate. O
  primeiro colocado é a recomendação consultiva; o gestor pode selecionar qualquer candidato.
- Persistir escolhas por gestor, sem modificar o ranking compartilhado, e auditá-las.

## Consequências

A infraestrutura e os endpoints ficam funcionais, mas os dados reais permanecem sem ranking até a
aprovação das entradas pendentes. A associação setorial não será inferida do CSV. Mudanças nas
rubricas, faixas, mapeamento ou seleção de candidatos exigem novas versões, preservando a
reprodução dos diagnósticos anteriores.
