# Revisão administrativa e conexões de benchmarks

O administrador usa a mesma autenticação, com o papel `ADMIN` verificado no
backend. Após o login, a interface abre `#/revisao`; o cadastro público continua
criando apenas gestores. O acesso administrativo não exige mudar o perfil de
uma conta de gestor.

A fila consulta `GET /api/v1/review/benchmark-cases`, com `status`, `limit` e
`offset`. A resposta informa `next_offset`. O detalhe retorna apenas os campos
necessários à revisão: contexto, ações/resultados relatados, pendências, declaração,
referência oficial, fontes, autorizações e prévia pública. Não retorna plano,
perguntas, conversas ou prompts privados.

O título gerado no relatório inicia o rascunho público do caso. O revisor pode
editar o resumo antes de aprovar. A API valida o texto contra contatos, dados
pessoais evidentes, links e instruções de alto risco. Aprovar exige as autorizações
de publicação e contato e um relatório concluído. A decisão grava revisor, data,
comentário e texto aprovado; somente casos pendentes podem mudar de estado.

Ao abrir uma prioridade, a interface solicita a classificação contextual por IA
dos casos existentes aprovados. Requisições simultâneas para o mesmo problema e
sessão são reunidas. A inferência permanece versionada e persistida em `ai_runs`,
com explicação e confiança; a interface não decide similaridade por palavras-chave.
A janela de candidatos permanece limitada a 50 casos autorizados mais recentes,
excluindo os do próprio gestor antes de aplicar esse limite.

O resultado do gestor inclui a geometria validada da região do caso de origem e
o contato institucional autorizado. O botão de mapa abre o marcador e o cartão
de contato. O ponto representa o centro regional, não o endereço do órgão. Sem
coordenadas, o cartão permanece disponível sem criar posição fictícia.
As respostas públicas continuam sem contato, relatório privado ou explicação
contextual de outro gestor. Sair da conta limpa o caso selecionado.

Os ícones usam `@phosphor-icons/react`, com importações diretas e estilo duotone.
As transições existentes continuam respeitando a preferência de movimento reduzido.
