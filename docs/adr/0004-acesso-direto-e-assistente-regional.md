# ADR 0004 — Entrada do gestor e leitura regional com IA

Data: 13/09/2026. Status: implementado a partir da solicitação de melhorar o acesso à IA e eliminar a confusão entre login, perfis e consulta pública.

## Problema

A entrada padrão abria o mapa público e chamava a ida ao login de troca de perfil. Após o cadastro havia outro login manual. A IA ficava acessível apenas dentro de um fluxo vinculado a ranking READY, indisponível na base local por pendências metodológicas. Além disso, a integração de CEP omitia `/api` da rota oficial da BrasilAPI e impedia cadastros válidos.

## Decisão

Uma entrada institucional com login/cadastro e link secundário para Dados públicos. Cadastro bem-sucedido abre a sessão automaticamente. Confirmação da jurisdição permite corrigir CEP e setor; Minha conta oferece essas mesmas alterações posteriormente. URLs com fragmentos distinguem assistente, prioridades, mapa, conta e dados públicos. Consultar os dados públicos não encerra a sessão do gestor. A restauração consulta o perfil atual no servidor.

Adicionar uma fatia de IA de leitura, anterior ao ranking, que interpreta apenas os agregados públicos da importação mais recente. A seleção territorial é determinística por nome municipal normalizado e UF obtida do código IBGE; a avaliação municipal tem preferência. Ausência municipal admite agregado estadual explicitamente identificado. Distrito Federal tem recorte próprio. Ausência de correspondência não produz uma análise inventada.

Não enviar informações pessoais, credenciais, comentários confidenciais, geometrias extensas ou a base inteira. O setor é contexto do gestor e não constitui um recorte setorial da avaliação. Nenhuma ferramenta da IA pode alterar dados, construir ranking, registrar execução ou publicar casos. A saída deve citar apenas as fontes fornecidas. O questionário continua pertencendo ao fluxo de plano após escolha de prioridade validada.

## Operação e rastreabilidade

Reutilizar o adaptador stateless de Responses API com schema de resposta restrita, purpose próprio e configuração de modelo/limites do chatbot. Persistir finalidade REGIONAL_ASSISTANT, recurso do gestor, hash do contexto/pergunta, fontes, versões, resposta, tokens e latência em ai_runs. Repetições do mesmo usuário/contexto/pergunta reutilizam resultado concluído. Limitar novas consultas a vinte por hora e duas tentativas por entrada. Perguntas não são persistidas em texto livre; a interface mantém a resposta durante a navegação da sessão e limpa ao mudar o contexto ou sair.

## Consequências

A leitura assistida torna-se utilizável sem aprovar uma metodologia de priorização inexistente. Ranking, questionário, plano e benchmark preservam seus requisitos de evidências, autorização e revisão. A consulta pública passa a explicar origem e natureza dos dados, sem assumir um perfil fictício.
