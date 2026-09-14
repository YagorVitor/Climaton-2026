# ADR 0005 — Prioridades iniciais e perguntas adaptativas

Data: 13/09/2026. Status: implementado conforme solicitação do responsável pelo produto de gerar o top 3 e habilitar escolha → perguntas da IA → plano → chat lateral. A orientação posterior explicita que os temas das perguntas são escolhidos pela IA conforme o problema, sem roteiro temático fixo.

## Decisão

A composição da aplicação habilita a geração do diagnóstico inicial durante a consulta autenticada do top 3. Não há inferência longa nessa leitura: o serviço materializa e ordena os registros públicos reais da importação concluída mais recente, preservando IDs e snapshots. Confirmação territorial continua obrigatória. Testes podem desabilitar o comportamento por injeção.

Uma ordenação inicial identificada por `governance-gap-v1` usa somente lacunas observadas: `SEM_PROGRESSO` antes de `INICIAL`; empates pela ordem do registro na fonte. A representação interna usa 100 e 50 para essas duas classes. Esses valores não são estimativas de impacto ou urgência. A interface destaca a classificação observada, explica a regra e permite a escolha de qualquer item do ranking completo.

Os quatro critérios do modelo multicritério permanecem nulos, com cobertura zero e confiança não estimada. Seus pesos 30/25/25/20 e sua validação original permanecem disponíveis para diagnósticos com evidências completas. Um diagnóstico inicial não substitui um diagnóstico multicritério READY existente. Esta decisão complementa a ADR 0002: não se exige completar critérios ausentes para iniciar um plano consultivo a partir de uma lacuna real.

A correspondência territorial exige mesma UF e prefere nome municipal normalizado. Na ausência de avaliação municipal, usa a estadual ou distrital, com identificação do recorte na interface e no snapshot do questionário. Os dados não passam a ter recorte setorial por causa do setor da conta. Uma nova importação gera novos snapshots; geometria e fonte de uma execução existente ficam congeladas. Dados confidenciais, consolidados, não avaliados, não aplicáveis e sem descrição seguem excluídos pela materialização.

O ranking inicial permanece na área de gestor, sem ser publicado automaticamente na consulta pública. A seleção humana continua autenticada, autorizada e auditada.

## Perguntas, plano e conversa

O questionário aceita critérios não estimados somente quando a versão é `governance-gap-v1`. A IA recebe problema, fonte, recorte territorial e lacunas explícitas. Produz exatamente cinco perguntas, cada uma com três alternativas, escolhendo as informações que mais alterariam um bom plano para aquele caso. Orçamento, capacidade ou conhecimento prévio são temas possíveis, não obrigatórios.

O plano incorpora as respostas registradas, propõe responsáveis, recursos e prazos relativos e mantém a decisão de aceitar ou recusar com o gestor. As versões dos prompts do questionário e plano foram atualizadas. O chat existente acompanha perguntas e plano, com atalho para esclarecer a pergunta atual. A resposta deve usar linguagem simples e evitar IDs internos. Estado, propriedade, limites e encerramento continuam controlados no backend.

## Verificação

Testes cobrem geração automática idempotente, exclusão de registros inadequados, ordenação, não imputação dos critérios, atualização por importação, confirmação territorial, isolamento por UF, não publicação automática e abertura de questionário a partir do top 3.

Verificação adicional em navegador e banco separados usou dados públicos reais e OpenAI real: top 3, perguntas específicas, chat durante perguntas, plano baseado nas alternativas, chat do plano e retomada após recarregar. A geração verificada levou aproximadamente 10 segundos para perguntas e 15 segundos para o plano; esses tempos são observados, não garantias de disponibilidade.
