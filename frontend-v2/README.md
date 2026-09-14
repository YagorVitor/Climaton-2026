# Écodados — frontend WebGIS

Aplicação React 18 + Vite, Tailwind CSS e Mapbox GL JS construída sobre os contratos reais do
backend. Não contém ranking, questionário, plano ou resposta de IA simulados.

## Navegação e IA

A entrada padrão é o login. `#/cadastro` cria uma conta e inicia a sessão; confirme ou corrija
o CEP institucional antes de continuar. O menu autenticado contém `#/assistente`, `#/prioridades`,
`#/mapa` e `#/conta`. `#/dados` é uma consulta pública, acessível sem login, que preserva a sessão
de quem já entrou. Sair limpa a área privada imediatamente; restaurar consulta o perfil atual.

O assistente interpreta agregados públicos reais da região, mesmo sem ranking READY, por meio de
`/manager/assistant/context` e `/manager/assistant/questions`. A chave OpenAI fica no backend.
Se não houver avaliação municipal, a interface identifica o recorte estadual ou distrital utilizado.
Os planos continuam exigindo prioridade validada e o questionário 5 × 3. Perguntar ao assistente
não cria nem aprova um ranking ou plano.

## Executar

Com MongoDB e FastAPI já iniciados:

```bash
cd frontend-v2
cp .env.example .env.local
# opcional: substitua o token público Mapbox em VITE_MAPBOX_ACCESS_TOKEN
npm ci
npm run dev
```

Configure um token público Mapbox `pk.*` em `VITE_MAPBOX_ACCESS_TOKEN`, restringindo-o aos
domínios autorizados. Nenhum token é embutido no bundle ou mantido como fallback no código.
O alias `VITE_MAPBOX_TOKEN` também é aceito; `VITE_MAPBOX_ACCESS_TOKEN` tem precedência.
Use Node.js 22 ou superior para executar a suíte atual de testes.

Acesse `http://127.0.0.1:5174`. A API permanece em `http://127.0.0.1:8000` e é acessada pelo
proxy local do Vite.

Para abrir pela rede local (por exemplo, `10.x.x.x`), use HTTPS. Navegadores não permitem
geolocalização em HTTP remoto e o Écodados bloqueia envio de senha, CPF e telefone nessa condição.
Crie um certificado de desenvolvimento confiável com `mkcert`, mantenha-o em `.cert/` (ignorado
pelo Git), configure os caminhos `DEV_HTTPS_KEY_PATH` e `DEV_HTTPS_CERT_PATH` em `.env.local` e
execute `npm run dev`. O certificado precisa incluir o IP ou hostname usado no navegador.

Para produção:

```bash
npm test
npm run build
npm run preview
```

### Verificação para apresentação

A visão cidadã carrega os dados públicos independentemente da restauração da sessão e oferece
nova tentativa em caso de indisponibilidade. O painel inclui a cobertura do CSV mesmo sem ranking
aprovado. A busca por região aceita nomes sem acentos; estado e município são identificados
separadamente. Benchmarks possuem uma camada própria e os casos sem posição continuam no painel.

Em uma instalação nova, importar o CSV e sincronizar as malhas não cria um ranking `READY` nem
casos de benchmark aprovados. O diagnóstico ainda depende da definição de metodologia, fontes e
região; a inferência de diagnóstico não é disparada automaticamente pelo login. Não apresente
fixtures sintéticas de teste como casos institucionais reais.

O mapa usa um bundle separado, carregado sob demanda, e depende da disponibilidade do Mapbox.
A visão de painel permanece acessível quando o mapa não pode ser carregado.

## Estrutura

- `src/config/mapbox.js`: configuração única do provedor e fallback territorial;
- `src/hooks/useMapbox.js`: instância, resize, listeners e cleanup do Mapbox;
- `src/hooks/useGeolocation.js`: permissão, posição, erro e nova tentativa;
- `src/components/map/`: canvas, controles, camadas e marcador do usuário;
- `GET /manager/geospatial-context`: fonte regional única para câmera, fronteira, agregado e métricas;
- `src/api.js`: único cliente dos contratos HTTP existentes.

## Fluxos integrados

- cadastro com máscaras de CPF, telefone e CEP;
- login, refresh de sessão, logout e confirmação de jurisdição;
- top 3, ranking paginado, detalhe, critérios, fonte, cobertura e confiança;
- entrada separada para gestor e cidadão;
- Mapbox GL com lifecycle idempotente, geolocalização, filtros e contingência estática para perda de WebGL;
- globo 3D com foco regional, fronteira versionada e agregado territorial validado pelo backend;
- seleção humana auditada e questionário real de exatamente 5 perguntas × 3 alternativas;
- geração e revisão do plano, chatbot restrito, etapas e progresso do backend;
- declaração de conclusão, relatório privado e submissão de benchmark para revisão;
- retomada do fluxo persistido após fechar, recarregar ou entrar novamente.

O access token fica somente em memória. O refresh token permanece em `sessionStorage` enquanto o
backend não oferecer sessão por cookie `HttpOnly`. Nunca coloque `OPENAI_API_KEY` em uma variável
`VITE_*`; toda chamada de IA é feita exclusivamente pelo backend.

O frontend não geocodifica cidade/UF nem inventa posições. A geometria regional, quando aprovada,
é emitida pelo backend com fonte e versão. Problemas climáticos continuam representados como um
agregado regional, nunca como endereço físico. Sem geometria aprovada, o globo permanece na visão
nacional e informa `PENDING_GEOMETRY`. O gestor inicia focado em sua jurisdição e pode usar **Ver
Brasil** para exibir todas as regiões retornadas por `GET /api/v1/public/problems`; o cidadão usa
essa visão pública diretamente. Benchmarks só recebem marcador quando o backend fornece o
centroide regional versionado em `position`; caso contrário permanecem na listagem, sem posição
simulada.

A aplicação abre no login de e-mail e senha. **Consultar dados públicos** abre as avaliações e o
mapa sem exigir uma conta. Cadastro e confirmação territorial continuam identificados como etapas
do primeiro acesso. A camada verde-petróleo representa maturidade/cobertura observada no CSV,
enquanto vermelho/amarelo/verde continuam reservados ao ranking determinístico `READY`.
