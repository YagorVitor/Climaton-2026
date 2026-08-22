# Écodados — frontend WebGIS

Aplicação React 18 + Vite, Tailwind CSS e Mapbox GL JS construída sobre os contratos reais do
backend. Não contém ranking, questionário, plano ou resposta de IA simulados.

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

Acesse `http://127.0.0.1:5174`. A API permanece em `http://127.0.0.1:8000` e é acessada pelo
proxy local do Vite.

Para produção:

```bash
npm test
npm run build
npm run preview
```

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
nacional e informa `PENDING_GEOMETRY`. Benchmarks públicos sem coordenadas permanecem somente na
listagem, sem marcadores simulados.
