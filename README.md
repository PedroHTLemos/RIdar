# RIdar

[![CI](https://github.com/PedroHTLemos/RIdar/actions/workflows/ci.yml/badge.svg)](https://github.com/PedroHTLemos/RIdar/actions/workflows/ci.yml)

Assistente RAG (busca com geração aumentada) que responde perguntas sobre releases de resultados trimestrais de empresas da B3: WEG (WEGE3), Magazine Luiza (MGLU3), Itaú Unibanco (ITUB4) e Petrobras (PETR4). Cada resposta cita o documento e a página de origem, e o sistema recusa quando a informação não está na base. Os números de cada release são tratados como texto citado, não como cálculo: a API não faz conta sobre eles.

[Demo](https://ridar-demo.vercel.app) · [API](https://ridar-api.vercel.app)

> Projeto de portfólio. Não é recomendação de investimento, nem análise de compra ou venda de ativos.

![Comparação de receita líquida da WEG entre o 2T26 e o 3T26, com variação publicada e fontes agrupadas por lado](docs/demo.png)

> Projetos complementares: [AsyncTask Hub](https://github.com/PedroHTLemos/async-task-hub) e [API Gateway com Rate Limiting e Cache](https://github.com/PedroHTLemos/api-gateway-rate-limit-cache).

## Destaques

- **26 de 26 perguntas que devem ser respondidas trazem o valor certo citado na v3-final.** São 40 perguntas no total, com a mesma medida na v2, e a citação com o valor não era medida na v2 ([decisão 12](#12-avaliação-com-juiz-e-medidor-determinístico)).
- **14 de 14 recusas com o motivo certo.** As três de empresa fora da base saem antes de qualquer provedor, sem custo de LLM ([decisão 3](#3-recusa-antecipada-antes-de-qualquer-chamada-paga)).
- **22 de 22 partes dos comparativos com o valor certo e a citação com o valor,** contra 15 de 21 citações com o valor na base anterior ao redesenho por lado ([decisão 5](#5-perguntas-comparativas-por-lado-sem-conta-feita)).
- **Busca híbrida testada e não adotada:** 25 de 26 contra 24 de 26 da vetorial, sem regressão e com ganho de um item ([decisão 6](#6-busca-híbrida-medida-e-não-adotada)).
- **483 testes no backend e 95 no frontend, todos executados no CI** a cada push e pull request ([CI](#ci)).

## Stack

| Categoria | Tecnologia e versão |
|---|---|
| Linguagem (backend) | Python 3.12 (`requires-python >=3.12`; ambiente local 3.12.16) |
| API | FastAPI 0.165.1 e Uvicorn 0.55.0, com extras `standard` |
| Validação e configuração | Pydantic 2.14.4 e pydantic-settings 2.16.4 |
| Acesso ao banco | SQLAlchemy 2.1.9, psycopg 3.3.9 (binário), Alembic 1.20.1 e pgvector (cliente Python) 0.5.1 |
| Banco de dados | PostgreSQL 18 com pgvector 0.8.7 (imagem `pgvector/pgvector:0.8.7-pg18-trixie`) |
| Embeddings | Gemini `gemini-embedding-001`, via google-genai 3.7.0, com 1536 dimensões |
| Geração e juiz | DeepSeek `deepseek-flash` (gerador) e `deepseek-v4-pro` (juiz e avaliação), via SDK openai 3.63.0 |
| HTTP, retentativas e logs | httpx 0.29.0, tenacity 9.1.4 e structlog 26.1.0 |
| Extração de PDF | docling 2.156.0 e pdfplumber 0.11.11, no grupo `ingest` (fora da imagem da API) |
| Tipos e lint (backend) | mypy 2.4.1 (strict) e ruff 0.17.6 |
| Testes (backend) | pytest 9.2.0, pytest-asyncio 1.5.0, respx 0.23.1 e Testcontainers 4.15.0 |
| Frontend | React 19.3.1, TypeScript 6.0.3, Vite 8.4.1 e Tailwind CSS 4.3.5 |
| Testes e lint (frontend) | Vitest 5.1.2, Testing Library (react 16.3.3, dom 10.4.2, jest-dom 8.0.0, user-event 14.6.14), jsdom 31.0.1, ESLint 10.16.0 e typescript-eslint 8.74.0 |
| Gerenciadores | uv 0.13.12 com `uv.lock`, npm com `package-lock.json` e Node 24 |
| Hospedagem e CI | Vercel (plano Hobby), Neon (PostgreSQL) e GitHub Actions |

As dependências diretas do backend estão travadas com `==` em `backend/pyproject.toml`, e o frontend usa versões exatas em `frontend/package.json`. Os resolvidos transitivos ficam em `uv.lock` e `package-lock.json`.

## Sumário

- [Destaques](#destaques)
- [Stack](#stack)
- [Arquitetura](#arquitetura)
- [Funcionalidades e Endpoints](#funcionalidades-e-endpoints)
- [Decisões técnicas](#decisões-técnicas)
- [Limitações conhecidas](#limitações-conhecidas)
- [Demonstração](#demonstração)
- [Como rodar](#como-rodar)
- [Configuração](#configuração)
- [Testes](#testes)
- [Avaliação](#avaliação)
- [CI](#ci)
- [Deploy](#deploy)
- [Próximos passos](#próximos-passos)
- [Licença](#licença)

## Arquitetura

### Fluxo de uma pergunta

```mermaid
flowchart TB
    Q["POST /ask"] --> RL{"Limite por IP<br/>10 em 600 s?"}
    RL -- excedido --> R429["429 rate_limited"]
    RL -- ok --> CA{"Resposta em cache?"}
    CA -- sim --> CR["Resposta com cached: true"]
    CA -- não --> CMP{"Pergunta comparativa?"}
    CMP -- não --> EMP{"Empresa e trimestre<br/>estão na base?"}
    CMP -- sim --> LADOS["Lados: empresa x trimestre, até 4"]
    LADOS --> LFORA{"Lado sem trecho<br/>na base?"}
    LFORA -- sim --> LAUS["Lado marcado como ausente"]
    LFORA -- não --> BUSCA
    LAUS --> BUSCA
    EMP -- não --> R1["Recusa sem provedor"]
    EMP -- sim --> DIA{"Teto diário<br/>e orçamento?"}
    DIA -- atingido --> R2["Recusa sem provedor"]
    DIA -- ok --> EMB["Embedding da pergunta<br/>Gemini"]
    EMB --> BUSCA["Top-8 por cosseno<br/>um filtro por lado, se comparação"]
    BUSCA --> LIM{"1º trecho ≥ 0,68?"}
    LIM -- não --> R3["Recusa sem LLM"]
    LIM -- sim --> RES{"A reserva do pior caso<br/>cabe no orçamento?"}
    RES -- não --> R4["Recusa budget_exhausted"]
    RES -- sim --> LLM["DeepSeek deepseek-flash<br/>JSON com citações [n]"]
    LLM --> VAL["A API valida as citações<br/>e descarta as inexistentes"]
    VAL --> SOBRA{"Sobrou citação válida?"}
    SOBRA -- não --> R5["Recusa"]
    SOBRA -- sim --> OUT["Resposta com fontes"]
```

- A checagem de empresa e trimestre usa só a base. Empresa citada pelo código ou pelo nome, mas fora da base, também é recusada antes de qualquer chamada. Os nomes vêm da carteira do Ibovespa (`backend/data/empresas_b3.yaml`, 76 empresas).
- O limite de similaridade (`RAG_MIN_SIMILARITY`, 0,68) vale para o 1º trecho. Se ele não passa, nenhum trecho segue para o modelo.
- Quando o limite passa, os trechos recuperados (`RAG_TOP_K`, 8) vão todos para o modelo.
- Em comparação, cada lado tem a sua própria busca, filtrada pela empresa e pelo trimestre (`RAG_TOP_K_LADO`, 8). A numeração das citações segue os lados, não a similaridade.
- A API confere cada citação contra os trechos enviados. Citação que não existe é descartada.

### Pipeline de ingestão

```mermaid
flowchart LR
    A["Catálogo<br/>backend/data/sources.yaml"] --> B["Download do PDF<br/>ou --local"]
    B --> C{"Trimestre da capa e<br/>páginas 1 a 3 batem?"}
    C -- não --> X["Documento failed"]
    C -- sim --> D["docling<br/>texto e tabelas"]
    D --> E["Chunks de texto ~500 tokens,<br/>com sobreposição ~50<br/>tabelas com cabeçalho"]
    E --> F["Gemini gemini-embedding-001<br/>1536 dimensões"]
    F --> G[("chunks com embedding<br/>índice HNSW, cosseno")]
```

### Modelo de dados

```mermaid
erDiagram
    companies ||--o{ documents : "ticker"
    documents ||--o{ chunks : "document_id, CASCADE"
    companies {
        text ticker PK
        text name
        text sector
    }
    documents {
        bigint id PK
        text ticker FK
        smallint fiscal_year
        smallint fiscal_quarter
        text status
        char sha256 UK
    }
    chunks {
        bigint id PK
        bigint document_id FK
        text ticker
        int page
        text kind
        int chunk_index
        text content
        vector embedding
    }
    ask_logs {
        bigint id PK
        timestamptz created_at
        text question
        bool refused
        text refusal_reason
        float top_similarity
        bigint_array retrieved_chunk_ids
        int input_tokens
        int output_tokens
        float cost_usd
        bool provider_called
    }
```

`ask_logs` não tem chave estrangeira: guarda os ids dos chunks recuperados, sem a resposta completa nem os trechos. As colunas `model`, `latency_ms`, `error` e `prompt_version` também estão lá; o diagrama mostra só as principais.

### Estrutura de pastas

```
backend/
├── ridar/
│   ├── api/        rotas /ask, /catalog e /health, schemas e dependências
│   ├── clients/    Gemini (embedding) e DeepSeek (geração)
│   ├── core/       configuração, banco e logs
│   ├── db/         modelos SQLAlchemy: companies, documents, chunks, ask_logs
│   ├── ingest/     catálogo, download, extração, tabelas, chunking e embedding
│   └── rag/        consulta, lados, prompt, citações, limites e orçamento
├── eval/           avaliação: conjunto, gerador, juiz, medidor e varredura
│   └── results/    resultados versionados (JSON e Markdown)
├── migrations/     Alembic (0001 a 0004)
├── data/           sources.yaml (catálogo) e empresas_b3.yaml (76 empresas)
├── scripts/        carga para produção e comparação de extratores
└── tests/          unit/ e integration/ (Testcontainers)
frontend/
└── src/
    ├── components/ AnswerView, SourcesPanel, SourceCard, TopBar e outros
    ├── lib/        KPI, comparações, tabelas, links, saúde da API e recusas
    └── App.tsx
docs/               prints usados no README
.github/workflows/  ci.yml
docker-compose.yml  Postgres com pgvector (host 5433)
```

## Funcionalidades e Endpoints

- **Pergunta simples:** resposta curta, com citações `[n]` que apontam para empresa, trimestre, página e excerto do PDF. Número sai com a unidade gravada na ingestão, quando há.
- **Comparação:** entre trimestres ou entre empresas, até 4 lados (empresa x trimestre). Lado sem trecho na base é dito na resposta. A variação aparece só se um trecho citado a publicar. A API não faz conta.
- **Recusa explícita:** motivo próprio para cada caso (`no_relevant_context`, `quarter_not_in_base`, `company_not_in_base`, `out_of_scope`), sem dar opinião nem recomendação.
- **Demo:** limite por IP, teto diário, orçamento do DeepSeek e cache de respostas. Detalhes em [Deploy](#deploy).
- **Interface:** terminal em três colunas (cobertura, resposta e fontes). Nas tabelas, a fonte mostra o período citado, o comparável e a Δ%.

### Endpoints

| Método | Rota | O que faz | Códigos |
|---|---|---|---|
| GET | `/health` | Confere a conexão com o banco | 200 `{"status":"ok"}`; 503 `{"status":"error"}` sem banco |
| GET | `/catalog` | Lista empresas e os trimestres que já têm embedding | 200, lista de `{ticker, name, quarters}` |
| POST | `/ask` | Responde com fontes ou recusa com motivo | 200 (resposta ou recusa, campo `refused`); 422 pergunta fora de 3 a 500 caracteres ou trimestre inválido; 429 `rate_limited`, com `Retry-After`; 502 falha no provedor |

Corpo de `POST /ask`: `question` (obrigatória, 3 a 500 caracteres), `ticker` e `quarter` (opcionais; sem eles, a API identifica empresa e trimestre na pergunta).

## Decisões técnicas

Cada decisão segue o mesmo formato: problema, decisão, alternativa descartada (quando houve) e como foi verificada.

### 1. Docling para texto e tabelas

- **Problema:** as tabelas dos releases não têm linhas de grade. Na estratégia por linhas do pdfplumber, nenhuma tabela foi achada nas páginas testadas da WEG.
- **Decisão:** docling, fixado em 2.156.0, com OCR desligado e reconhecimento de tabelas ligado. O pdfplumber fica só na checagem de trimestre da capa.
- **Alternativa descartada:** pdfplumber como extrator principal.
- **Como foi verificado:** testes de extração (`tests/unit/test_extract_docling.py`, com PDF sintético, e `tests/unit/test_tables.py`). A comparação com o pdfplumber nas páginas da WEG foi manual e não tem arquivo de resultado.

### 2. Limiar 0,68 e top-k 8 pela varredura

- **Problema:** o limiar inicial veio de 5 perguntas de teste e precisava de uma medida com o conjunto de avaliação.
- **Decisão:** varredura de limiar de 0,60 a 0,76 e de top-k de 4 a 12, sem chamar provedor. Mantidos 0,68 e 8.
- **Alternativa descartada:** top-k 10 ganharia 1 item (nt04), mas gastaria 26% mais tokens de entrada por pergunta.
- **Como foi verificado:** varredura no PR #18 ([`2026-12-08-1c1f972-varredura.md`](backend/eval/results/2026-12-08-1c1f972-varredura.md)). Achado: o top-1 das 26 perguntas que devem responder fica entre 0,7304 e 0,8225, e o das 7 que devem recusar e chegam à busca fica entre 0,6890 e 0,7849. Os dois grupos se sobrepõem, então o limiar sozinho não separa o que se responde do que se recusa.

### 3. Recusa antecipada antes de qualquer chamada paga

- **Problema:** pergunta sobre empresa fora da base, trimestre que não está na base ou pedido de opinião gastava embedding e geração antes de ser recusada.
- **Decisão:** a checagem de empresa (código ou nome de uma das 76 empresas do Ibovespa), de trimestre e de escopo acontece antes do provedor, com motivo próprio.
- **Alternativa descartada:** deixar o modelo recusar. Cada pergunta fora da base custaria as chamadas de embedding e de geração.
- **Como foi verificado:** as 14 recusas da v2 têm o motivo certo, e as 3 de empresa saem sem custo de LLM ([`2026-12-08-20654c5-v2-respostas.md`](backend/eval/results/2026-12-08-20654c5-v2-respostas.md)). Testes em `tests/unit/test_rag_empresas.py` (3) e `tests/integration/test_ask_db.py` (20). A recusa por trimestre aparece no exemplo de [Demonstração](#exemplos-reais-de-api), com `input_tokens` zero.

### 4. Filtro pela empresa citada

- **Problema:** a busca olhava o trimestre inteiro, com todas as empresas, mesmo quando a pergunta citava uma empresa.
- **Decisão:** se a pergunta cita uma empresa da base pelo código (WEGE3), pelo nome usual ou pelo primeiro nome (WEG, Itaú), a busca filtra pelo ticker.
- **Como foi verificado:** PR [#24](https://github.com/PedroHTLemos/RIdar/pull/24). Medição no commit `2586d51` ([`2026-12-08-2586d51-v3-filtro-empresa.md`](backend/eval/results/2026-12-08-2586d51-v3-filtro-empresa.md)): hit@k estrito 24/26, igual à v2, e 14/14 nas recusas. Testes em `tests/unit/test_rag_query.py` (48).

### 5. Perguntas comparativas por lado, sem conta feita

- **Problema:** a comparação precisa dos trechos de cada lado, e a resposta não pode tirar uma diferença ou um percentual que o release não publica.
- **Decisão:** cada lado (empresa x trimestre, até 4) tem a sua busca, filtrada. Lado sem trecho é dito na resposta. A variação entra só se um trecho citado a publicar. O código não calcula diferença nem percentual.
- **Alternativa descartada:** o modelo fazer a conta. A métrica "conta feita" mede esse caso, e na v3-final ela não ocorre em nenhum dos 12 comparativos.
- **Como foi verificado:** PRs [#26](https://github.com/PedroHTLemos/RIdar/pull/26) e [#27](https://github.com/PedroHTLemos/RIdar/pull/27). Medidas na [tabela de comparativos](#avaliação): valor certo por parte 22/22 e citação com o valor 22/22 na v3-final, contra 15/21 na base. Testes em `tests/unit/test_rag_comparacao.py` (10), `tests/integration/test_ask_comparacao_db.py` (8) e `frontend/src/components/AnswerView.test.tsx` (7).

### 6. Busca híbrida medida e não adotada

- **Problema:** o nt04 e o nt08 ficavam fora do top-8 da busca vetorial, e a hipótese era combinar com full-text.
- **Decisão:** medir vetorial, full-text e híbrida (fusão RRF, com grade de k e de tamanho do pool) no mesmo conjunto. A busca segue vetorial.
- **Alternativa descartada:** híbrida como padrão. Ganhou só o nt04 (25/26 contra 24/26), com latência p50 de 6,3 a 7,3 ms contra 3,4 ms da vetorial. Full-text sozinho regrediu 9 itens.
- **Como foi verificado:** [`2026-12-08-59e89f2-busca.md`](https://github.com/PedroHTLemos/RIdar/blob/feat/busca-hibrida/backend/eval/results/2026-12-08-59e89f2-busca.md), na branch `feat/busca-hibrida` (commit 9f99d35). O histórico está no PR [#23](https://github.com/PedroHTLemos/RIdar/pull/23), fechado sem merge.

### 7. Orçamento da demo com reserva do pior caso

- **Problema:** uma demo pública que usa uma chave paga precisa de um teto que não passe do limite mesmo com cópias concorrentes da API.
- **Decisão:** antes de cada chamada ao DeepSeek, a API reserva o pior caso: entrada estimada e saída máxima, em todas as tentativas. Se o gasto somado com a reserva passar de `DEEPSEEK_BUDGET_USD`, a pergunta é recusada com `budget_exhausted`. Em produção o teto é de US$ 1,90, e a reserva de cada pergunta no pior caso custa cerca de US$ 0,0097.
- **Como foi verificado:** `tests/unit/test_limites_demo.py` (18), `tests/integration/test_demo_db.py` (9) e `tests/unit/test_rag_estimativa.py` (3). A calibragem usa 0,6 caractere por token, acima do maior valor medido nas rodadas de avaliação (0,52).

### 8. Limites por IP e por dia

- **Problema:** a demo pública precisa de um limite para que uma pessoa ou um script não a consuma.
- **Decisão:** 10 perguntas por IP a cada 600 s, em memória de cada cópia da API. Um teto de 300 perguntas por dia, contado no banco, só para as que chegam a um provedor. Com `TRUST_PROXY=true`, o IP é o último valor de `X-Forwarded-For`.
- **Como foi verificado:** em produção, a 11ª pergunta em 10 min do mesmo IP retornou 429 com `Retry-After`, mesmo com `X-Forwarded-For` falso em cada uma. Testes em `tests/unit/test_limites_demo.py` e em `tests/integration/test_demo_db.py`, que checa que o teto diário conta só o que chegou a um provedor.

### 9. Papel `ridar_api` no Neon

- **Problema:** a API em produção não deve usar o dono do banco.
- **Decisão:** um papel próprio, `ridar_api`, criado por SQL no Neon, fora do repositório. Ele não herda `neon_superuser` e tem SELECT nas tabelas `companies`, `documents` e `chunks`, SELECT e INSERT em `ask_logs`, e DELETE negado.
- **Como foi verificado:** conferido à mão em 2026-12-08: o papel não tem `neon_superuser` e um DELETE feito com ele falha com erro 42501 (permissão negada). Não há teste automatizado para isso. A API em produção conecta pela URL pooled com esse papel (ver [Banco](#banco)).

### 10. Deploy gratuito na Vercel e no Neon

- **Problema:** o projeto é de portfólio, sem orçamento para infraestrutura.
- **Decisão:** Vercel no plano Hobby, para a API (função Python) e o frontend, e Neon no plano gratuito, em São Paulo. O único gasto é o DeepSeek, e a aplicação limita esse gasto.
- **Como foi verificado:** medidas de produção em 2026-12-08, descritas em [Deploy](#deploy): `/health` levou 4,06 s a frio e 0,13 a 0,15 s a quente, e o cabeçalho `x-vercel-id` confirma a região `gru1`.

### 11. Testcontainers para a integração com Postgres real

- **Problema:** os testes de integração precisam de pgvector e do comportamento de transação do Postgres de verdade.
- **Decisão:** Testcontainers sobe um Postgres com pgvector descartável para a sessão de testes. Sem Docker, esses testes são pulados com aviso. No CI, a variável `CI=true` transforma a falta de Docker em erro.
- **Alternativa descartada:** service container no CI. No PR [#21](https://github.com/PedroHTLemos/RIdar/pull/21), o job do backend levou 45 s com Testcontainers, contra 59 s com o service container.
- **Como foi verificado:** os 54 testes de `tests/integration/` rodam no CI com Testcontainers.

### 12. Avaliação com juiz e medidor determinístico

- **Problema:** medir se uma resposta com número está certa sem revisar cada uma à mão.
- **Decisão:** um medidor determinístico decide valor, escala e sinal. O juiz (`deepseek-v4-pro`) entra só quando o parser não decide, e para a fidelidade: se cada afirmação tem suporte nos trechos citados.
- **Como foi verificado:** na v2, o juiz decidiu 1 dos 26 valores (`por juiz: 1` em [`2026-12-08-20654c5-v2-respostas.md`](backend/eval/results/2026-12-08-20654c5-v2-respostas.md)). O juiz oscila: no nt02, duas repetições com os mesmos trechos deram veredito diferente ([`2026-12-08-b54a277-diag-nt02-repeticao.json`](backend/eval/results/2026-12-08-b54a277-diag-nt02-repeticao.json)), o que está documentado em [Limitações](#limitações-conhecidas). O medidor tem 32 testes em `tests/unit/test_eval_numeros.py`.

### 13. Itaú só nas páginas 1 a 33

- **Problema:** o PDF inteiro do Itaú estouraria a cota gratuita de embeddings, e as demonstrações contábeis seguintes repetem números que já estão na análise gerencial.
- **Decisão:** o catálogo tem `first_page: 1` e `last_page: 33` para o ITUB4 ([`backend/data/sources.yaml`](backend/data/sources.yaml)).
- **Como foi verificado:** o intervalo está no catálogo, e a ingestão o grava no nome do extrator, então uma mudança reprocessa o documento. Não há arquivo de resultado para essa escolha.

## Limitações conhecidas

- **O conjunto é pequeno.** São 40 perguntas, das quais 26 devem ser respondidas, e 12 comparativos. Um item vale cerca de 4 pontos percentuais no conjunto de 40 e cerca de 8 no de 12.
- **O juiz é da mesma família do gerador.** Os dois são DeepSeek, o que pode favorecer as respostas do próprio modelo.
- **O juiz oscila.** Na v3-final, o nt02 foi marcado como sem suporte uma frase que repete o valor de [3] (R$ 3.872.617 mil), e esse valor está no trecho. Em duas repetições com os mesmos trechos, o veredito mudou entre fiel e não fiel. Por isso a fidelidade da v3-final é 25/26, e não 26/26 ([`2026-12-08-b54a277-diag-nt02-repeticao.json`](backend/eval/results/2026-12-08-b54a277-diag-nt02-repeticao.json)).
- **O medidor também erra.** Na v1-base, o juiz marcou o nd13 como sem suporte, embora todos os números estivessem nos trechos citados. Na v2, o medidor marcou escala errada no nd08, uma resposta que traz o valor exato e o arredondado, ambos corretos.
- **Recuperação.** O nt04 tem o trecho de origem na posição 9, fora do top-8.
- **nt08: tabela dividida.** A tabela 17 da Petrobras (resultado financeiro) está em dois chunks. O trecho de origem (chunk 659) não traz "líquido" nem o nome da empresa, e fica na posição 30 da busca vetorial, fora do top-8. Na v3-final, o valor "-R$ 1.526 milhões" sai com sinal negativo, e o medidor v5 o lê assim, mas o trecho de origem continua fora dos k. A busca híbrida não resolve esse caso ([decisão 6](#6-busca-híbrida-medida-e-não-adotada)).
- **Tabelas com cabeçalho numérico.** Tabelas da Petrobras cujo cabeçalho é numérico saem sem nome de coluna e sem unidade. Ver [Ingestão](#ingestão).
- **Citação estrita x citação com o valor.** A estrita exige que a citação seja da mesma página do trecho de origem. A com o valor aceita qualquer trecho citado do mesmo ticker e trimestre que traga o valor. As duas são medidas porque respondem perguntas diferentes.
- **Trimestre só como coluna de outro release.** Um trimestre que aparece só como coluna, como o 1T26 numa tabela do release do 2T26, é recusado, mesmo quando o número está no trecho.
- **Limite por IP em memória.** Cada cópia da função em produção tem o seu contador. Se houver mais de uma cópia ativa, o limite real por IP pode ser maior que 10 a cada 10 min. O teto diário e o orçamento valem para todas as cópias, porque ficam no banco.
- **Reserva sem teto de contexto.** A estimativa usa caracteres vezes 0,6, sem limite de contexto. O prompt real mede cerca de 5 mil tokens com 8 trechos, e o teto de contexto precisa ser maior que isso.
- **Itaú só nas páginas 1 a 33.** Ver [decisão 13](#13-itaú-só-nas-páginas-1-a-33).

## Demonstração

- **Demo:** https://ridar-demo.vercel.app, que chama a API em https://ridar-api.vercel.app.
- **Prints:** a comparação está acima. Abaixo, a resposta no celular e a recusa com motivo.

![Resposta no celular, 390 px](docs/terminal-mobile-390.png)

![Recusa com motivo e log de similaridade](docs/terminal-recusa-1440.png)

![Estado vazio, com consultas sugeridas e matriz de cobertura](docs/terminal-vazio-1440.png)

### Exemplos reais de API

Os três exemplos abaixo foram rodados contra a API local (`uvicorn`, com o Postgres do Compose), em 2026-12-08. Os excertos longos foram cortados com `…`, e os demais campos são os da resposta.

**Pergunta simples** com empresa e trimestre:

```bash
curl -s http://localhost:8000/ask -H 'Content-Type: application/json' \
  -d '{"question": "Qual a receita líquida da WEG no 3T26?", "ticker": "WEGE3", "quarter": "3T26"}'
```

```json
{
  "answer": "A receita operacional líquida da WEG foi R$ 10.860.809 mil no 3T26 [1].",
  "refused": false,
  "refusal_reason": null,
  "citations": [
    {
      "n": 1,
      "ticker": "WEGE3",
      "quarter": "3T26",
      "page": 1,
      "excerpt": "Retorno Sobre o Capital Investido | 3T26: 33,2% | 2T26: 33,6% | AH% 3T26 vs 2T26: -0,4 pp | 3T25: 32,4% | AH%…",
      "source_url": "https://api.mziq.com/mzfilemanager/v2/d/50c1bd3e-8ac6-42d9-884f-b9d69f…",
      "unit": "R$ mil"
    }
  ],
  "usage": {
    "input_tokens": 6212,
    "output_tokens": 50,
    "cache_hit_tokens": 1152,
    "latency_ms": {
      "embed": 554,
      "search": 51,
      "llm": 1570,
      "total": 2227
    }
  },
  "retrieval": {
    "top_k": 8,
    "retrieved": 8,
    "top_similarity": 0.7578244353637449,
    "min_similarity": 0.68
  },
  "cached": false,
  "lados": null
}
```

**Pergunta comparativa**, sem empresa nem trimestre nos campos: a API identifica os dois lados na pergunta. Os números `[8]`, `[9]` e `[14]` são os das citações, e a variação de 7,1% vem de um trecho que a publica (`[9]`).

```bash
curl -s http://localhost:8000/ask -H 'Content-Type: application/json' \
  -d '{"question": "Compare a receita líquida da WEG no 2T26 e no 3T26"}'
```

```json
{
  "answer": "A receita operacional líquida da WEG foi R$ 10.143,6 milhões no 2T26 [8] e R$ 10.860,8 milhões no 3T26 [14], com alta de 7,1% do 2T26 para o 3T26 [9].",
  "refused": false,
  "refusal_reason": null,
  "citations": [
    {
      "n": 8,
      "ticker": "WEGE3",
      "quarter": "2T26",
      "page": 1,
      "excerpt": "Destaques A Receita Operacional Líquida (ROL) foi de R$ 10.143,6 milhões no 2T26, 0,6% inferior ao 2T25 e 7,1%…",
      "source_url": "https://api.mziq.com/mzfilemanager/v2/d/50c1bd3e-8ac6-42d9-884f-b9d69f…",
      "unit": null
    },
    {
      "n": 9,
      "ticker": "WEGE3",
      "quarter": "3T26",
      "page": 5,
      "excerpt": "Receita Operacional Líquida | 3T26: 10.860.809 | 2T26: 10.143.555 | AH% 3T26 vs 2T26: 7,1% | 3T25: 10.271.522…",
      "source_url": "https://api.mziq.com/mzfilemanager/v2/d/50c1bd3e-8ac6-42d9-884f-b9d69f…",
      "unit": "R$ mil"
    },
    {
      "n": 14,
      "ticker": "WEGE3",
      "quarter": "3T26",
      "page": 1,
      "excerpt": "Destaques A Receita Operacional Líquida (ROL) foi de R$ 10.860,8 milhões no 3T26, 5,7% superior ao 3T25 e 7,1%…",
      "source_url": "https://api.mziq.com/mzfilemanager/v2/d/50c1bd3e-8ac6-42d9-884f-b9d69f…",
      "unit": null
    }
  ],
  "usage": {
    "input_tokens": 11027,
    "output_tokens": 96,
    "cache_hit_tokens": 1152,
    "latency_ms": {
      "embed": 487,
      "search": 27,
      "llm": 1352,
      "total": 1879
    }
  },
  "retrieval": {
    "top_k": 8,
    "retrieved": 16,
    "top_similarity": 0.77548696921727,
    "min_similarity": 0.68
  },
  "cached": false,
  "lados": [
    {
      "ticker": "WEGE3",
      "trimestre": "2T26",
      "presente": true
    },
    {
      "ticker": "WEGE3",
      "trimestre": "3T26",
      "presente": true
    }
  ]
}
```

**Recusa** por trimestre fora da base. Não há chamada a provedor: `input_tokens` e `output_tokens` são zero.

```bash
curl -s http://localhost:8000/ask -H 'Content-Type: application/json' \
  -d '{"question": "Qual a receita líquida da WEG no 1T19?", "ticker": "WEGE3", "quarter": "1T19"}'
```

```json
{
  "answer": "Ainda não tenho o release desse trimestre na base.",
  "refused": true,
  "refusal_reason": "quarter_not_in_base",
  "citations": [],
  "usage": {
    "input_tokens": 0,
    "output_tokens": 0,
    "cache_hit_tokens": 0,
    "latency_ms": {
      "embed": 0,
      "search": 0,
      "llm": 0,
      "total": 2
    }
  },
  "retrieval": null,
  "cached": false,
  "lados": null
}
```

## Como rodar

### Pré-requisitos

- Docker, para o Compose e para os testes de integração.
- Python 3.12 e [uv](https://docs.astral.sh/uv/) 0.13.12 (a versão do CI), para o backend.
- Node 24 (a versão do CI), para o frontend.
- Chaves `GEMINI_API_KEY` e `DEEPSEEK_API_KEY`, para a ingestão e para as perguntas que chegam ao embedding e à geração. Sem elas, o `/ask` só responde às recusas antecipadas.

### Docker Compose

1. Copie o arquivo de exemplo e preencha as variáveis:

   ```bash
   cp .env.example .env
   ```

   Defina `POSTGRES_PASSWORD`. As chaves `GEMINI_API_KEY` e `DEEPSEEK_API_KEY` são necessárias para a ingestão e para as perguntas que passam das recusas antecipadas.

2. Suba os serviços:

   ```bash
   docker compose up -d --build
   ```

   O serviço `db` sobe com healthcheck (`pg_isready`). Depois, o `api` roda `alembic upgrade head` e inicia o uvicorn.

3. Confira a API:

   ```bash
   curl http://localhost:8000/health
   # {"status":"ok"}
   ```

O banco fica exposto no host na porta **5433**, para não colidir com um Postgres local na 5432.

### Sem Docker

Com o banco do Compose de pé, e as variáveis `POSTGRES_*` do `.env` apontando para `localhost:5433` (são os valores do `.env.example`):

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn ridar.api.main:app --reload
```

Frontend, com a API no ar em `localhost:8000`:

```bash
cd frontend
npm ci
npm run dev        # http://localhost:5173
```

`CORS_ORIGINS` no backend libera as origens do frontend (padrão `http://localhost:5173`).

### Ingestão

O catálogo fica em `backend/data/sources.yaml`. Cada entrada tem a URL oficial do release, e a ingestão confere se o trimestre da primeira página bate com o catálogo. Os PDFs são baixados para `backend/data/pdfs/`, que não vai para o git.

```bash
cd backend
# Baixa, extrai e faz o chunking, sem gravar no banco nem chamar o Gemini
uv run --group ingest python -m ridar.ingest --ticker WEGE3 --dry-run

# Ingestão real: grava documentos e chunks e gera os embeddings (precisa de GEMINI_API_KEY)
uv run --group ingest python -m ridar.ingest --ticker WEGE3

# Reprocessa mesmo um documento já embedado: apaga e recria os chunks
uv run --group ingest python -m ridar.ingest --ticker WEGE3 --force

# Não baixa: usa o PDF já salvo em backend/data/pdfs/<ticker>_<trimestre>.pdf
uv run --group ingest python -m ridar.ingest --ticker MGLU3 --local
```

- `--local` existe para releases que o site de RI bloqueia para download automatizado (Magalu e Itaú, por exemplo). Baixe o PDF pelo navegador e salve com o nome padrão, como `backend/data/pdfs/MGLU3_2T26.pdf`. A URL do catálogo continua sendo a origem do documento.
- A checagem de trimestre segue esta ordem, e o primeiro passo que achar um trimestre decide: texto da página 1 pelo docling; texto da página 1 pelo pdfplumber (a capa às vezes não vira texto no docling, porque o OCR fica desligado); e, só se nada foi achado, as páginas 2 e 3 pelo docling. Reconhece `3T26`, `3T 2026`, `3° Trimestre de 2026` e formas parecidas. Se o trimestre encontrado for diferente do catálogo, o documento falha.
- A ingestão é idempotente: um PDF já embedado, com o mesmo sha256 e o mesmo extrator, é pulado. Se o extrator mudar de versão, o documento é reprocessado sem `--force`. Se a execução for interrompida, a próxima retoma só os chunks sem embedding. Os limites de ritmo do Gemini ficam em `GEMINI_RPM`, `GEMINI_TPM` e `GEMINI_RPD`.
- Tabelas viram trechos próprios, com seção, título, unidade e cabeçalho de colunas no topo. Cada linha sai como `rótulo | coluna: valor`, e os números ficam como estão no PDF. A unidade (`R$ mil`, `R$ milhões`, `R$ bilhões`) vem da legenda, do cabeçalho ou do texto logo acima da tabela; sem nenhuma delas, o campo fica vazio.
- Colunas de variação recebem o nome do período: `Var(%)` vira `Var% 2T26 vs 2T25`, com os dois períodos à esquerda. `AV%` e `Part(%)` são participação, não variação.
- Intervalo de páginas: o catálogo aceita `first_page` e `last_page` (base 1, inclusivo) por documento. Os números de página das citações são os do PDF original.

## Configuração

Variáveis lidas por `backend/ridar/core/config.py`, de variáveis de ambiente ou de um `.env` na raiz ou em `backend/`. Os segredos não têm padrão e não aparecem aqui com valor.

| Variável | Descrição | Padrão |
|---|---|---|
| `DATABASE_URL` | URL completa do Postgres, com `sslmode` quando precisar. Tem precedência sobre `POSTGRES_*` | sem padrão |
| `POSTGRES_HOST`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Conexão, quando `DATABASE_URL` não existe | sem padrão |
| `POSTGRES_PORT` | Porta do Postgres | 5432 |
| `GEMINI_API_KEY` | Chave do Gemini (segredo) | sem padrão |
| `DEEPSEEK_API_KEY` | Chave do DeepSeek (segredo) | sem padrão |
| `GEMINI_EMBEDDING_MODEL` | Modelo de embedding | `gemini-embedding-001` |
| `EMBEDDING_DIMENSIONS` | Dimensões do vetor | 1536 |
| `GEMINI_RPM`, `GEMINI_TPM`, `GEMINI_RPD` | Limites de ritmo do Gemini: requisições por minuto, tokens por minuto e requisições por dia | 100, 30000, 1000 |
| `GEMINI_COUNT_MODE` | Como o lote conta no limite: `item` ou `request` | `item` |
| `GEMINI_BATCH_SIZE` | Textos por lote de embedding (1 a 100) | 25 |
| `DEEPSEEK_BASE_URL` | Endpoint do DeepSeek | `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | Modelo do gerador | `deepseek-flash` |
| `RAG_TOP_K` | Trechos recuperados numa pergunta simples | 8 |
| `RAG_TOP_K_LADO` | Trechos recuperados por lado numa comparação | 8 |
| `RAG_MIN_SIMILARITY` | Limiar de similaridade do 1º trecho | 0.68 |
| `CORS_ORIGINS` | Origens do frontend, separadas por vírgula | `http://localhost:5173` |
| `LOG_LEVEL` | Nível de log | `INFO` |
| `RATE_LIMIT_PER_IP`, `RATE_LIMIT_WINDOW_S` | Perguntas por IP na janela, em segundos | 10, 600 |
| `TRUST_PROXY` | Lê o IP do `X-Forwarded-For` (atrás de proxy, como a Vercel) | `false` |
| `DAILY_ASK_LIMIT` | Perguntas por dia que chegam a um provedor | 300 |
| `DEEPSEEK_BUDGET_USD` | Orçamento acumulado do DeepSeek na demo, em US$ (produção: 1.90) | 2.0 |
| `DEEPSEEK_PRICE_INPUT_PER_M`, `DEEPSEEK_PRICE_INPUT_CACHED_PER_M`, `DEEPSEEK_PRICE_OUTPUT_PER_M` | Preços do deepseek-flash, em US$ por milhão de tokens, no horário de pico | 0.3, 0.006, 1.2 |
| `CACHE_MAX`, `CACHE_TTL_S` | Respostas em cache: quantidade e tempo de vida, em segundos | 200, 86400 |
| `EVAL_MODEL` | Gerador da avaliação | `deepseek-v4-pro` |
| `EVAL_PRICE_INPUT_PER_M`, `EVAL_PRICE_INPUT_CACHED_PER_M`, `EVAL_PRICE_OUTPUT_PER_M` | Preços da avaliação, separados da demo | 1.32, 0.044, 3.96 |
| `EVAL_BUDGET_USD` | Teto de gasto de uma rodada de avaliação | 1.0 |

Frontend (`frontend/.env.example`), lidas no build e no dev:

| Variável | Descrição | Padrão |
|---|---|---|
| `VITE_API_URL` | Endereço da API, sem barra no fim | `http://localhost:8000` |
| `VITE_SITE_URL` | Endereço público do site, para tornar absoluta a `og:image` | relativo |
| `VITE_REPO_URL` | Link do repositório no cabeçalho. Vazio ou ausente esconde o link | ausente |

## Testes

### Como executar

Backend (em `backend/`), com os mesmos comandos do CI:

```bash
uv run ruff check .
uv run mypy
uv run pytest
```

Frontend (em `frontend/`):

```bash
npm run lint
npm run typecheck
npm test
npm run build
```

Os testes unitários não precisam de banco nem de rede: o download usa respx, o Gemini e o DeepSeek são substituídos por fakes, e os PDFs são gerados no próprio teste. Os de integração sobem um Postgres com pgvector descartável via Testcontainers e precisam de Docker. Para usar o banco do Compose em vez do container, defina `RIDAR_TEST_PG_HOST`, `RIDAR_TEST_PG_PORT`, `RIDAR_TEST_PG_DB`, `RIDAR_TEST_PG_USER` e `RIDAR_TEST_PG_PASSWORD`. O banco precisa terminar em `_test`.

### Contagem por arquivo

Contagem do `pytest --collect-only` e do Vitest, na versão de 2026-12-08. Não inclui `conftest.py`, `pdf_factory.py` nem `__init__.py`, que não têm testes.

| Arquivo | Testes | O que cobre |
|---|---|---|
| `tests/integration/test_ask_comparacao_db.py` | 8 | Comparações no `/ask` contra Postgres real |
| `tests/integration/test_ask_db.py` | 20 | `/ask` contra Postgres real, com Gemini e DeepSeek falsos |
| `tests/integration/test_catalog_db.py` | 2 | `/catalog` lista só os trimestres com embedding |
| `tests/integration/test_demo_db.py` | 9 | Limites da demo contra Postgres real: o teto diário conta só o que chega ao provedor |
| `tests/integration/test_pipeline_db.py` | 15 | Pipeline de ingestão contra Postgres real, sem rede |
| `tests/unit/test_app_without_database.py` | 2 | A API importa e responde sem as variáveis do banco |
| `tests/unit/test_ask_schema.py` | 2 | Schema da resposta: recuperação opcional nas recusas antecipadas |
| `tests/unit/test_blocks.py` | 32 | Detecção de unidade e de trimestre nos blocos do texto |
| `tests/unit/test_catalog.py` | 13 | Validação do catálogo `sources.yaml` |
| `tests/unit/test_chunking.py` | 20 | Chunking de texto e de tabela |
| `tests/unit/test_clients.py` | 3 | Clientes do Gemini e do DeepSeek, com embedding de consulta |
| `tests/unit/test_config.py` | 14 | Configuração por variável de ambiente e padrões |
| `tests/unit/test_download.py` | 10 | Download do PDF, sha256 e rejeição de conteúdo inesperado |
| `tests/unit/test_embed.py` | 21 | Embeddings em lotes e limites de ritmo |
| `tests/unit/test_eval_amostra.py` | 8 | Amostragem de trechos para o conjunto de avaliação |
| `tests/unit/test_eval_comparativos.py` | 50 | Medição dos comparativos: conta feita e variação publicada |
| `tests/unit/test_eval_comparativos_esquema.py` | 14 | Esquema dos itens comparativos |
| `tests/unit/test_eval_conjunto.py` | 17 | Geração e validação do conjunto de avaliação |
| `tests/unit/test_eval_gerador.py` | 11 | Gerador de respostas da avaliação |
| `tests/unit/test_eval_juiz_metricas.py` | 11 | Formato do veredito do juiz |
| `tests/unit/test_eval_numeros.py` | 32 | Parser de números: escala, sinal e arredondamento |
| `tests/unit/test_eval_orcamento.py` | 6 | Orçamento e custo da avaliação |
| `tests/unit/test_eval_rodar.py` | 7 | Runner da avaliação e cache de embedding |
| `tests/unit/test_eval_varrer.py` | 15 | Varredura de limiar e top-k |
| `tests/unit/test_extract_docling.py` | 2 | Adaptador do docling (só com `--group ingest`) |
| `tests/unit/test_health.py` | 2 | `/health` com e sem banco |
| `tests/unit/test_limites_demo.py` | 18 | Limitador por IP, janela, chave do cache, custo e orçamento |
| `tests/unit/test_rag_answer.py` | 18 | Prompt e validação das citações |
| `tests/unit/test_rag_comparacao.py` | 10 | Lados da comparação e ausência por lado |
| `tests/unit/test_rag_empresas.py` | 3 | Lista das 76 empresas e detecção por nome |
| `tests/unit/test_rag_estimativa.py` | 3 | Estimativa da reserva do orçamento |
| `tests/unit/test_rag_excerpt.py` | 10 | Recorte do excerto em torno do número citado |
| `tests/unit/test_rag_prompt_comparacao.py` | 8 | Regras de comparação e de sinal no prompt |
| `tests/unit/test_rag_query.py` | 48 | Normalização de trimestre e de empresa na pergunta |
| `tests/unit/test_tables.py` | 19 | Unidade e nomes de coluna em tabelas |
| **Total** | **483** | |

| Arquivo | Testes | O que cobre |
|---|---|---|
| `frontend/src/App.test.tsx` | 13 | Página inteira: status da API, cobertura e matriz no estado vazio |
| `frontend/src/api.test.ts` | 3 | Cliente da API: erro 429 e URL padrão |
| `frontend/src/components/AnswerView.test.tsx` | 7 | Resposta em comparação: um chip e um card por lado |
| `frontend/src/components/SourceCard.test.tsx` | 10 | Cartão de fonte: período citado, Δ% e unidade |
| `frontend/src/components/SourcesPanel.test.tsx` | 2 | Painel de fontes, agrupado por lado |
| `frontend/src/components/TopBar.test.tsx` | 2 | Link do repositório no cabeçalho |
| `frontend/src/lib/answer-parts.test.ts` | 3 | Separação de texto e marcadores `[n]` |
| `frontend/src/lib/citation.test.ts` | 8 | Frase do marcador e números da resposta |
| `frontend/src/lib/comparacao.test.ts` | 14 | Chips e cards por lado |
| `frontend/src/lib/health.test.ts` | 2 | Aviso de `/health` acima do tempo limite |
| `frontend/src/lib/kpi.test.ts` | 7 | KPI da pergunta simples, a partir da primeira citação |
| `frontend/src/lib/links.test.ts` | 3 | Link do repositório: URL vazia, sem barra final, rótulo |
| `frontend/src/lib/refusal.test.ts` | 7 | Motivo da recusa e log de similaridade |
| `frontend/src/lib/table.blocks.test.ts` | 7 | Blocos de tabela dos trechos reais |
| `frontend/src/lib/table.test.ts` | 7 | Leitura de linhas de tabela e de Δ% |
| **Total** | **95** | |

### Resultado da última execução

Execução de 2026-12-08, com Python 3.12.16, uv 0.13.12, pytest 9.2.0, Node v24.13.1 e Vitest 5.1.2.

- Backend: `ruff check` e `mypy` passam. `pytest`: **483 passed, 4 warnings in 46.49s**. Os 4 avisos são de depreciação do docling.
- Frontend: `lint` e `typecheck` passam. `vitest run`: **Test Files 15 passed (15), Tests 95 passed (95)**.

## Avaliação

O conjunto de avaliação mede o que o projeto promete: a resposta cita a fonte certa, traz o número certo e recusa quando não deve responder. Os números vêm de rodadas versionadas em `backend/eval/results/`. Cada rodada tem um JSON, com os itens, e um Markdown, com o resumo.

**Conjunto.** 40 perguntas revisadas à mão: 26 que devem ser respondidas e 14 que devem ser recusadas. As 26 foram geradas pelo `deepseek-v4-pro` a partir de trechos sorteados com semente fixa (42). Cada número foi conferido no trecho e no PDF. As recusas foram escritas à mão: trimestre fora da base, métrica que o release não traz, empresa fora da base e pedido de opinião. A v3 acrescentou 12 comparativos (6 entre trimestres, 4 entre empresas e 2 parciais), que não entram nos 40.

**O que é medido.**

- **Recuperação:** se o trecho de origem está entre os recuperados (hit@k, estrito e por página).
- **Recusa:** se a pergunta foi recusada, e se o motivo bate com o esperado.
- **Número:** valor, escala e sinal. Um parser determinístico decide. O juiz só entra quando o parser não decide.
- **Citação:** se o trecho citado é o de origem (estrita) ou se algum trecho citado traz o valor (citação com o valor).
- **Fidelidade:** um juiz (`deepseek-v4-pro`) vê a pergunta, a resposta e os trechos citados inteiros, e diz se cada afirmação tem suporte.
- **Conta feita:** se a resposta comparativa fez uma diferença ou um percentual que o release não publica.
- **Custo, latência** (p50 e p95) e **tamanho da resposta**.

**Resultados.** v1-base e v2-respostas usam o mesmo conjunto de 40 perguntas, com limiar 0,68 e top-k 8. A v3-final foi rodada com o prompt v6.2 e reavaliada com o medidor v5. O arquivo do conjunto ganhou os 12 comparativos, por isso o hash mudou (ver `conjunto_sha256_anterior` no resumo da v3-final).

<!-- fonte: backend/eval/results/2026-12-08-e1989ce-v1-base.json, 2026-12-08-20654c5-v2-respostas.json e 2026-12-08-b54a277-v3-final.json (agregado e itens); tokens e latência em v3-final = médias e p50 dos 40 itens, recusas incluídas; PR #19 -->

| Medida (40 itens) | v1-base | v2-respostas | v3-final |
|---|---|---|---|
| Hit@k estrito (26 perguntas que devem responder) | 24/26 | 24/26 | 24/26 |
| Hit@k por página | 24/26 | 24/26 | 24/26 |
| Recusas certas (14) | 14/14 | 14/14 | 14/14 |
| Motivo certo nas recusas | 11/14 | 14/14 | 14/14 |
| Valor certo | 26/26 | 26/26 | 26/26 |
| Escala certa | 26/26 | 25/26 | 26/26 |
| Sinal certo | 26/26 | 26/26 | 26/26 |
| Citação correta (estrita, mesma página) | 26/26 | 26/26 | 26/26 |
| Citação com o valor | não medida | não medida | 26/26 |
| Fiel aos trechos (juiz) | 25/26 | 26/26 | 25/26 (o não fiel é o nt02) |
| Palavras por resposta (só respostas, 26 por rodada), média / máximo | 31,0 / 79 | 17,7 / 29 | 19,6 / 33 |
| Tokens de entrada por pergunta | 4.757 | 4.434 | 4.822 |
| Tokens de saída por pergunta | 66,6 | 43,7 | 46,6 |
| Latência p50 / p95 | 1.546 / 2.019 ms | 1.216 / 1.588 ms | 906 / 1.310 ms |

<!-- fonte: backend/eval/results/2026-12-08-e1989ce-v1-base.md, 2026-12-08-20654c5-v2-respostas.md e 2026-12-08-b54a277-v3-final.md (resumos); palavras = recalculadas a partir dos JSON com a definição atual (só respostas, sem recusas; 26 itens por rodada), sem chamar o modelo, e conferem com os resumos; tokens = média de tokens.entrada e tokens.saida dos itens no JSON, recusas incluídas -->

O custo sem cache é tokens vezes a tabela de preços (US$ 0,30 por milhão de entrada e US$ 1,20 de saída). O custo real não compara as rodadas, porque o cache de contexto do DeepSeek derrubou o custo real das duas rodadas medidas: US$ 0,0071 na v1 e US$ 0,0049 na v2.

**Comparativos (12 itens).** Base é a rodada `v3-comparacao-base`, de antes da redação por lado, e a v3-final é a versão atual.

<!-- fonte: backend/eval/results/2026-12-08-75a0d31-v3-comparacao-base.md (base) e 2026-12-08-b54a277-v3-final.md (v3-final, bloco de comparativos). Tokens de entrada e latência = média e p50 dos 12 itens no JSON, recusas contam zero -->

| Medida (12 comparativos) | v3-comparacao-base | v3-final |
|---|---|---|
| Hit@k estrito por parte | 13/22 (59%) | 22/22 (100%) |
| Valor certo por parte | 15/15 (100%) | 22/22 (100%) |
| Citação com o valor por parte | 15/21 (71%) | 22/22 (100%) |
| Citação correta por parte (estrita) | 10/21 (48%) | 14/22 (64%) |
| Ambas as partes certas | 2/10 (20%) | 4/10 (40%) |
| Parciais: lado base certo e ausência dita | 0/2 | 2/2 |
| Citação da variação (chunk do release) | 0/4 avaliados | 4/4 avaliados |
| Conta feita | 0 de 11 respondidos | 0 de 12 respondidos |
| Fiel aos trechos | 11/11 | 12/12 |
| Tokens de entrada por pergunta | 5.886 | 11.503 |
| Latência p50 / p95 | 1.858,0 / 2.971,9 ms | 1.042,5 / 1.234,2 ms |

**O que a v2 mudou.** Recusa antecipada de empresa fora da base, com a lista de 76 ações do Ibovespa. Prompt v5, com a primeira frase trazendo número, unidade e citação, e resposta de até duas frases. Excerto da citação ancorado no valor citado, não no ano.

**Achado da varredura (PR #18).** Varri o limiar de 0,60 a 0,76 e o top-k de 4 a 12, sem chamar provedor (ver [decisão 2](#2-limiar-068-e-top-k-8-pela-varredura)). Com k=10, ganharia 1 item (nt04) e gastaria 26% mais tokens de entrada por pergunta. Mantive 0,68 e top-k 8.

**Busca híbrida: medida e não adotada.** A medição usou os mesmos 26 itens que devem responder, com o filtro por empresa: a vetorial acerta 24/26 no hit@8 estrito, e as quatro combinações híbridas acertam 25/26, sem regressão, com ganho só no nt04. A busca segue vetorial ([decisão 6](#6-busca-híbrida-medida-e-não-adotada)).

<!-- fonte: branch feat/busca-hibrida (commit 9f99d35), backend/eval/results/2026-12-08-59e89f2-busca.md (resumo, regressões e ganhos, posição por item); PR #23 (histórico) -->

**Custo total da avaliação**, incluindo a geração do conjunto e todas as rodadas: US$ 0,79, de um teto de US$ 1,00.

<!-- fonte: backend/eval/.gastos.json (total_usd), arquivo local e fora do git -->

### Como reproduzir

Tudo sai de `backend/`. A avaliação grava em `backend/eval/results/`, nunca em `ask_logs`, e não usa o orçamento da demo.

```bash
uv run python -m eval.gerar_conjunto --seed 42                      # gera o conjunto (banco local)
uv run python -m eval.rodar --tag v2-respostas --limiar 0.68 --top-k 8
uv run python -m eval.rodar --tag teste --itens re01,nd13 --sem-juiz  # só alguns itens, sem juiz
uv run python -m eval.rodar --reavaliar <rodada.json>               # recalcula o medidor, sem chamar o gerador
uv run python -m eval.varrer                                        # varredura de limiar e top-k
```

O teto da avaliação é `EVAL_BUDGET_USD` (padrão 1,00). Ele é contado em `backend/eval/.gastos.json` e a rodada para antes de estourar.

## CI

O workflow `.github/workflows/ci.yml` roda em cada push para `main` e em cada pull request.

**Job `backend`** (Ubuntu, em `backend/`):

1. Checkout do repositório e instalação do uv 0.13.12, com cache do `uv.lock`.
2. `uv sync --locked --python 3.12`: instala exatamente o que está no `uv.lock`.
3. `uv run ruff check .`: lint.
4. `uv run mypy`: tipos, em modo strict.
5. `uv run pytest`: os 483 testes, incluindo os de integração, que sobem Postgres com pgvector pelo Testcontainers. Com `CI=true`, a falta de Docker vira erro em vez de pular testes.

**Job `frontend`** (Ubuntu, em `frontend/`, Node 24):

6. `npm ci`, a partir do `package-lock.json`.
7. `npm run lint`: ESLint.
8. `npm run typecheck`: `tsc --noEmit`.
9. `npm test`: Vitest, com os 95 testes.
10. `npm run build`: `tsc` e build do Vite.

**O que o CI não roda:**

- `ruff format --check`: a formatação é verificada antes do commit, fora do CI.
- A avaliação (`eval`): chama provedores e custa dinheiro.
- Testes de carga, ingestão real e checagem da API em produção.
- O deploy na Vercel: acontece fora deste workflow.

## Deploy

Produção: API em https://ridar-api.vercel.app e frontend em https://ridar-demo.vercel.app, na Vercel (plano Hobby, gratuito), com o banco no Neon, em São Paulo.

### Banco

- Banco: Neon, região AWS `sa-east-1` (São Paulo), PostgreSQL 18.7 com pgvector 0.8.7. É a mesma versão do banco local.
- Duas conexões, definidas por variável de ambiente, nunca no código ou no Git:
  - `NEON_DATABASE_URL`: conexão direta, com o dono do banco. Usada para migrações e carga.
  - `NEON_API_URL_POOLED`: pooler, com o papel `ridar_api`. Usada pela API em produção.
- Migrações: `DATABASE_URL="$NEON_DATABASE_URL" uv run alembic upgrade head`, em `backend/`.
- Carga da base (só `companies`, `documents` e `chunks`; `ask_logs` não vai): `NEON_DATABASE_URL=... backend/scripts/carregar_producao.sh`. O script pede confirmação antes de apagar o conteúdo do destino, faz a carga em uma transação e não imprime a URL.

### API

- Hospedagem: Vercel. A função Python é o próprio `backend/`, com `app` em `ridar/api/main.py` (`[tool.vercel]` no `pyproject.toml`). Em `backend/vercel.json`: região `gru1` (São Paulo, junto do Neon), `maxDuration` de 60 s, e `tests/`, `data/pdfs/`, `scripts/` e `migrations/` fora do bundle.
- Banco: a função usa a URL pooled do Neon com o papel `ridar_api`. Engine com pool pequeno (`pool_size=1`, `max_overflow=2`) e `prepare_threshold=None`, porque o pooler é PgBouncer em modo transação.
- Segredos: só nas variáveis de ambiente do projeto na Vercel, do tipo sensível: `GEMINI_API_KEY`, `DEEPSEEK_API_KEY` e `DATABASE_URL`. Não há segredo em `vercel.json`, no código ou no Git.
- Variáveis de produção além dos padrões: `TRUST_PROXY=true`, `DEEPSEEK_BUDGET_USD=1.90` e `CORS_ORIGINS` com a origem do frontend.

Medido em produção (1 amostra por medida, em 2026-12-08; não é benchmark):

- **Região:** a função roda em `gru1`, confirmado pelo `x-vercel-id` das respostas.
- **Latência a frio:** `/health` levou 4,06 s após cerca de 10 min parado. O `/ask` a frio não foi medido separadamente, porque a chamada a `/health` já aqueceu a instância.
- **Latência a quente:** `/health` entre 0,13 e 0,15 s; `/ask` com recusa por trimestre, sem provedor, entre 0,18 e 0,23 s.
- **Pergunta real** (receita líquida da WEG, 3T26): respondida com 5 citações (3T26, páginas 1, 5 e 10), similaridade do 1º trecho 0,757. Latência total de 2,6 s (embedding 388 ms, busca 60 ms, LLM 1436 ms) e 5,9 s no total da requisição HTTP.
- **Custo dessa pergunta:** US$ 0,000187 (entrada de 4929 tokens, sendo 4736 do cache; saída de 84), gravado em `ask_logs`.
- **Rate limit:** a 11ª pergunta em 10 min do mesmo IP retornou 429 com `Retry-After`, mesmo com `X-Forwarded-For` falso em cada uma.
- **Cache:** 9 de 10 repetições da mesma pergunta voltaram com `cached: true`, sem custo.
- **Build:** instalação das dependências em 7 s, com 30 MB de cache. `docling` e `pdfplumber` não entram no build.

### Frontend

- Hospedagem: Vercel, plano Hobby. Segundo projeto do repositório, com Root Directory `frontend` (preset Vite).
- Variáveis de build públicas (nenhuma é segredo): `VITE_API_URL`, a URL da API sem barra no fim, e `VITE_SITE_URL`, a URL da demo, usada para tornar absoluta a `og:image`.
- Sem `vercel.json` no frontend: a aplicação não tem rotas no cliente.
- CORS: a API aceita só a origem da demo, definida em `CORS_ORIGINS` no projeto da API.

Medido em produção (2026-12-08, uma amostra por medida):

- Preflight `OPTIONS /ask` com `Origin: https://ridar-demo.vercel.app`: 200, com `Access-Control-Allow-Origin` igual à origem da demo.
- Preflight com outra origem: 400, sem cabeçalho `Access-Control-Allow-Origin`.
- Pergunta real pelo site (receita líquida da WEG, 3T26): respondida com citações. Latência registrada pela API: 2,0 s no total (embedding 398 ms, busca 63 ms, LLM 1538 ms). Custo de US$ 0,000187, gravado em `ask_logs`.

### Limites da demo

A demo pública tem quatro proteções, todas configuráveis por variável de ambiente:

- **Por IP:** `RATE_LIMIT_PER_IP=10` perguntas a cada `RATE_LIMIT_WINDOW_S=600` s, em memória. Excedeu: HTTP 429 com `{"refusal_reason": "rate_limited", "retry_after_s": N}` e cabeçalho `Retry-After`. Com `TRUST_PROXY=true`, o IP é o último valor do `X-Forwarded-For`. O IP não é gravado em banco nem em log.
- **Diário:** `DAILY_ASK_LIMIT=300` perguntas por dia (fuso America/Sao_Paulo) que chegaram a chamar o embedding ou o LLM. Atingido: recusa `daily_limit`, sem chamar provedor.
- **Orçamento:** `DEEPSEEK_BUDGET_USD` no total, acumulado. Cada chamada grava tokens, com e sem cache, e `cost_usd` em `ask_logs`. Antes de chamar o DeepSeek, a API reserva o pior caso: a entrada estimada (caracteres x 0,6) e a saída máxima, em todas as tentativas. Se o gasto somado mais a reserva passar do orçamento, recusa `budget_exhausted`.
- **Cache:** respostas do modelo ficam em memória por 24 h (`CACHE_MAX=200`), com chave na pergunta normalizada, ticker, trimestre e versão do prompt. Resposta do cache traz `cached: true` e não gera gasto nem conta no limite diário. Recusas antecipadas e erros não entram no cache.

Preços usados (deepseek-flash, USD por milhão de tokens, horário de pico, o mais caro): entrada sem cache 0,30; entrada com cache 0,006; saída 1,20. Fonte: [página oficial de preços do DeepSeek](https://api-docs.deepseek.com/quick_start/pricing), consultada em 2026-12-08. Fora do pico o preço é metade; usar o pico deixa a reserva folgada.

## Próximos passos

Estas ainda não foram feitas:

- **Chunking de tabela com cabeçalho repetido.** Cada trecho de uma tabela longa repetiria o cabeçalho, para que unidade e colunas acompanhem os números. É o caso do nt08.
- **Trimestre que aparece só como coluna.** Hoje é recusado. Tratá-lo exigiria reconhecer o trimestre dentro da tabela de outro release.
- **Mais releases na base.** Hoje são 8 releases de 4 empresas.
- **Limite por IP compartilhado entre cópias.** Hoje o contador fica na memória de cada cópia da função. Um contador no banco seria o caminho.

## Licença

Distribuído sob a licença MIT. Veja [LICENSE](LICENSE).
