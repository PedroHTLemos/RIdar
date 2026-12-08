# RIdar

**Demo:** https://ridar-demo.vercel.app · **API:** https://ridar-api.vercel.app

Assistente RAG (busca com geração aumentada) que responde perguntas sobre releases de resultados trimestrais de empresas da B3 — WEG (WEGE3), Magazine Luiza (MGLU3), Itaú Unibanco (ITUB4) e Petrobras (PETR4). Cada resposta cita o documento e a página de origem, e o sistema recusa responder quando a informação não está na base.

![Comparação de receita líquida da WEG entre o 2T26 e o 3T26, com variação publicada e fontes agrupadas por lado](docs/demo.png)

> **Aviso:** este projeto é um portfólio técnico. Não é recomendação de investimento, nem análise de compra ou venda de ativos.

## Como funciona

Duas etapas: a ingestão transforma os PDFs oficiais em trechos pesquisáveis, e o `POST /ask` responde a uma pergunta usando só esses trechos.

```mermaid
flowchart TB
  subgraph ingestao["Ingestão (offline)"]
    direction LR
    A["PDF oficial do RI"] --> B["docling<br/>texto e tabelas"]
    B --> C["Chunks ~500 tokens<br/>sobreposição ~50"]
    C --> D["Gemini gemini-embedding-001<br/>1536 dimensões"]
    D --> E[("Postgres + pgvector<br/>índice HNSW")]
  end

  subgraph pergunta["POST /ask"]
    direction TB
    Q["Pergunta"] --> F{"Empresa e trimestre<br/>estão na base?"}
    F -- não --> R1["Recusa sem LLM"]
    F -- sim --> L{"Limite diário<br/>da demo?"}
    L -- atingido --> R2["Recusa sem provedor"]
    L -- ok --> G["Embedding da pergunta"]
    G --> H["Top-8 por similaridade<br/>de cosseno"]
    H --> I{"1º trecho ≥ 0,68?"}
    I -- não --> R3["Recusa sem LLM"]
    I -- sim --> O{"Orçamento do<br/>DeepSeek?"}
    O -- esgotado --> R4["Recusa sem provedor"]
    O -- ok --> J["DeepSeek deepseek-flash<br/>sem raciocínio, resposta em JSON"]
    J --> K["Valida citações:<br/>descarta as que não existem"]
    K --> M{"Sobrou citação válida?"}
    M -- não --> R5["Recusa"]
    M -- sim --> S["Resposta com fontes"]
  end

  E -.-> H
```

Pontos do fluxo:

- A checagem de empresa e trimestre usa só a base. Pergunta sobre algo fora dela é recusada antes de qualquer chamada a provedor.
- Empresa citada pelo código ou pelo nome, mas fora da base, também é recusada antes de qualquer chamada. Os nomes vêm da carteira do Ibovespa (`backend/data/empresas_b3.yaml`).
- O limite de similaridade (`RAG_MIN_SIMILARITY`, 0,68) vale para o 1º trecho. Se ele não passa, nenhum trecho segue para o modelo.
- Os trechos recuperados (`RAG_TOP_K`, 8) vão todos para o modelo quando o limite passa.
- O modelo responde em JSON, com citações numeradas. A API confere cada citação contra os trechos enviados.
- **Filtro por empresa** ([PR #24](https://github.com/PedroHTLemos/RIdar/pull/24)): quando a pergunta cita uma empresa da base pelo código (WEGE3), pelo nome usual ou pelo primeiro nome (WEG, Itaú), a busca cobre só essa empresa.
- **Comparações** ([PR #26](https://github.com/PedroHTLemos/RIdar/pull/26)): a pergunta pode comparar trimestres ou empresas. Os lados são empresas × trimestres, até 4, e cada lado tem a sua própria busca, filtrada pela empresa e pelo trimestre. Lado sem trecho na base é dito na resposta. A variação entra só se um trecho citado a publicar. Nenhuma conta é feita: diferença ou percentual só aparecem se um trecho citado os publicar.

## Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, pydantic-settings, structlog. Dependências com [uv](https://docs.astral.sh/uv/) (`uv.lock` versionado).
- **Banco:** PostgreSQL 18 com pgvector 0.8.7.
- **Embeddings:** Gemini `gemini-embedding-001`, com 1536 dimensões.
- **Geração:** DeepSeek `deepseek-flash`, pela API compatível com OpenAI.
- **Frontend:** React, Vite, TypeScript e Tailwind.
- **Qualidade:** ruff, mypy (strict), pytest, Vitest e CI no GitHub Actions.
- **Hospedagem:** Vercel (API e frontend) e Neon (Postgres).

## Decisões técnicas

- **Sem LangChain:** o pipeline é pequeno e cada etapa é explícita: chamadas diretas ao Gemini, ao DeepSeek e ao Postgres.
- **docling em vez de pdfplumber:** nas tabelas dos releases, sem linhas de grade, o pdfplumber (estratégia por linhas) não achou nenhuma tabela nas páginas testadas da WEG. O docling achou. O pdfplumber continua só na checagem de trimestre da capa.
- **1536 dimensões:** o índice HNSW do pgvector aceita até 2000.
- **Limite 0,68:** veio de 5 perguntas de teste. Na v2, a varredura de limiar e top-k com o conjunto de avaliação manteve o 0,68 (ver [Avaliação](#avaliação)).
- **Itaú só páginas 1–33:** o PDF inteiro estouraria a cota gratuita de embeddings, e as demonstrações contábeis seguintes repetem números já presentes na análise gerencial.
- **Banco com papel mínimo:** `ridar_api` tem só SELECT e INSERT em `ask_logs`. Foi criado por SQL porque papéis criados no painel do Neon herdam `neon_superuser`.
- **Proteções da demo:** limite por IP, teto diário, orçamento total do DeepSeek e cache. Em serverless, o teto diário e o orçamento valem para todas as cópias da função, porque ficam no banco. O limite por IP vale por cópia.
- **Custo zero de infraestrutura:** Vercel Hobby e Neon free. O único gasto é o DeepSeek, e a aplicação limita esse gasto.

Detalhes de cada proteção estão em [Limites da demo](#limites-da-demo), e a medição em produção, em [API em produção](#api-em-produção).

## Avaliação

<!-- fonte: backend/eval/conjunto.yaml (40 itens revisados) -->

**Conjunto.** 40 perguntas revisadas à mão: 26 que devem ser respondidas e 14 que devem ser recusadas. As 26 foram geradas pelo `deepseek-v4-pro` a partir de trechos sorteados com semente fixa (42). Cada número foi conferido no trecho e no PDF. As recusas foram escritas à mão: trimestre fora da base, métrica que o release não traz, empresa fora da base e pedido de opinião.

**O que é medido.**

- **Recuperação:** se o trecho de origem está entre os recuperados (hit@k, estrito e por página).
- **Recusa:** se a pergunta foi recusada, e se o motivo bate com o esperado.
- **Número:** valor, escala e sinal. Um parser determinístico decide. O juiz só entra quando o parser não decide.
- **Citação:** se o trecho citado é o de origem.
- **Fidelidade:** um juiz (`deepseek-v4-pro`) vê a pergunta, a resposta e os trechos citados inteiros, e diz se cada afirmação tem suporte.
- **Custo, latência** (p50 e p95) e **tamanho da resposta**.

**Antes e depois.** v1-base e v2-respostas, mesmo conjunto, limiar 0,68 e top-k 8.

<!-- fonte: backend/eval/results/2026-12-08-e1989ce-v1-base.json e 2026-12-08-20654c5-v2-respostas.json (agregado e itens); PR #19 -->

| Medida | v1-base | v2-respostas |
|---|---|---|
| Hit@k estrito (26 perguntas) | 24/26 | 24/26 |
| Recusas certas (14) | 14/14 | 14/14 |
| Motivo certo nas recusas | 11/14 | 14/14 |
| Valor certo | 26/26 | 26/26 |
| Citação correta | 26/26 | 26/26 |
| Fiel aos trechos (juiz) | 25/26 | 26/26 |
| Palavras, média / máximo | 31,0 / 79 | 17,7 / 29 |
| Tokens de saída por pergunta | 66,6 | 43,7 |
| Custo do flash por pergunta, sem cache | US$ 0,00151 | US$ 0,00138 |
| Latência p50 / p95 | 1.546 / 2.019 ms | 1.216 / 1.588 ms |

O custo sem cache é tokens × tabela de preços (US$ 0,30 por milhão de entrada e US$ 1,20 de saída). O custo real não serve para comparar: o cache de contexto do DeepSeek derrubou o custo real das duas rodadas (US$ 0,0071 e US$ 0,0049).

**O que a v2 mudou.**

- **Recusa antecipada de empresa fora da base:** nome ou código de uma das 76 ações da carteira do Ibovespa (lista em `backend/data/empresas_b3.yaml`) é recusado antes de qualquer provedor. Os três casos de empresa fora da base saem sem custo de LLM.
- **Prompt v5:** a primeira frase traz número, unidade e citação, e a resposta tem até duas frases.
- **Excerto da citação:** ancorado no valor citado, não no ano.

**Achado da varredura (PR #18).** Varri o limiar de 0,60 a 0,76 e o top-k de 4 a 12, sem chamar provedor. O top-1 das 26 perguntas que devem responder fica entre 0,7304 e 0,8225. O das 7 que devem recusar e chegam à busca fica entre 0,6890 e 0,7849. Os dois grupos se sobrepõem, então o limiar não separa o que se responde do que se recusa. Quem recusa é o filtro antecipado e o modelo. Mantive limiar 0,68 e top-k 8. Com k=10, ganharia 1 item (nt04) e gastaria 26% mais tokens de entrada por pergunta.

<!-- fonte: backend/eval/results/2026-12-08-1c1f972-varredura.json (distribuicao e grade) -->

**Custo total da avaliação**, incluindo a geração do conjunto e todas as rodadas: US$ 0,79, de um teto de US$ 1,00.

<!-- fonte: backend/eval/.gastos.json (total_usd), arquivo local e fora do git -->

**v3: filtro por empresa, comparações e medidor.** O conjunto tem 52 itens: os 40 da v2 e 12 comparativos (6 entre trimestres, 4 entre empresas e 2 parciais). A v3-final foi reavaliada com o `medidor-v5-2026-12`, que lê a escala entre mil, milhões e bilhões quando a unidade está declarada no trecho, e o sinal de `-R$` e de `(R$ x)`. A reavaliação não chama o modelo de resposta.

<!-- fonte: backend/eval/results/2026-12-08-20654c5-v2-respostas.json (v2) e 2026-12-08-b54a277-v3-final.json (v3-final, reavaliada com medidor-v5-2026-12, campos do resumo) -->

| Medida (40 itens) | v2-respostas | v3-final |
|---|---|---|
| Hit@k estrito (26 perguntas que devem responder) | 24/26 | 24/26 |
| Hit@k por página | 24/26 | 24/26 |
| Recusas certas | 14/14 | 14/14 |
| Motivo certo nas recusas | 14/14 | 14/14 |
| Valor certo | 26/26 | 26/26 |
| Escala certa | 25/26 | 26/26 |
| Sinal certo | 26/26 | 26/26 |
| Citação correta (estrita, mesma página) | 26/26 | 26/26 |
| Citação com o valor | não medida | 26/26 |
| Fiel aos trechos (juiz) | 26/26 | 25/26 (o não fiel é o nt02, ver limitações) |
| Palavras na resposta, média / máximo | 17,7 / 29 | 19,6 / 33 |
| Tokens de entrada por pergunta | 4.434 | 4.822 |
| Tokens de saída por pergunta | 43,7 | 46,6 |
| Latência p50 / p95 | 1.216,0 / 1.587,7 ms | 905,5 / 1.310,1 ms |

<!-- fonte: backend/eval/results/2026-12-08-20654c5-v2-respostas.md e 2026-12-08-b54a277-v3-final.md (resumo e por item). Tokens por pergunta = média de tokens.entrada e tokens.saida dos 40 itens no JSON, recusas incluídas -->

**Filtro por empresa (PR #24).** A medição do commit `2586d51`, com o medidor v4, ficou em 24/26 de hit@k estrito, igual à v2, e 14/14 nas recusas. Valor certo 26/26, citação estrita 26/26, citação com o valor 25/26 (o nd17, que a correção de escala do medidor v5 depois fechou) e fiel 25/26 (o nd16, que na v3-final voltou fiel).

<!-- fonte: backend/eval/results/2026-12-08-2586d51-v3-filtro-empresa.md (medidor-v4-2026-12) e PR #24 (https://github.com/PedroHTLemos/RIdar/pull/24) -->

**Busca híbrida: medida, não adotada.** A medição usou os mesmos 26 itens que devem responder, com o filtro por empresa. A vetorial acerta 24/26 no hit@8 estrito. As quatro combinações híbridas medidas (vetorial com full-text, fundidas por RRF) acertam 25/26, sem nenhuma regressão, e o único ganho é o nt04. A busca segue vetorial. O nt08 fica na posição 30 da vetorial e fora das 40 primeiras em todas as híbridas. A latência de busca no Postgres local tem p50 de 3,43 ms na vetorial e de 6,33 a 7,33 ms nas híbridas. A medição completa está em [`2026-12-08-59e89f2-busca.md`](https://github.com/PedroHTLemos/RIdar/blob/feat/busca-hibrida/backend/eval/results/2026-12-08-59e89f2-busca.md), na branch `feat/busca-hibrida`, e o histórico está no [PR #23](https://github.com/PedroHTLemos/RIdar/pull/23), fechado sem merge.

<!-- fonte: branch feat/busca-hibrida (commit 9f99d35), backend/eval/results/2026-12-08-59e89f2-busca.md (resumo, regressões e ganhos, posição por item); PR #23 (histórico) -->

**Comparações (12 comparativos).** A base é a rodada `v3-comparacao-base` (commit `75a0d31`). Nela, o cp02 foi recusado indevidamente. Na v3-final, nenhum comparativo é recusado.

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

**Limitações.**

- O conjunto é pequeno. Um item vale cerca de 4 pontos percentuais.
- O juiz é da mesma família do gerador (DeepSeek), o que pode favorecer as respostas do próprio modelo.
- Falsos positivos e negativos do medidor: na v1-base, o juiz marcou o nd13 como sem suporte, embora todos os números estivessem nos trechos citados. Na v2, o medidor marcou escala errada no nd08, uma resposta que traz o valor exato e o arredondado, ambos corretos.
- Recuperação: o nt04 tem a origem na posição 9, fora do top-8. O nt08 tem a origem fora até do top-12, por causa do chunking da tabela.
- Tabelas da Petrobras com cabeçalho numérico: ver [Ingestão](#ingestão).
- **nt08:** a tabela 17 da Petrobras (resultado financeiro) está dividida em dois chunks. O trecho de origem (chunk 659) não traz "líquido" nem o nome da empresa. Na busca vetorial ele fica na posição 30, fora do top-8. Na v3-final, o valor "-R$ 1.526 milhões" sai com sinal negativo e o medidor v5 o lê assim, mas o trecho de origem continua fora dos k.
- **Citação estrita x citação com o valor.** A estrita exige que a citação seja da mesma página do trecho de origem. A com o valor aceita qualquer trecho citado do mesmo ticker e trimestre que traga o valor. As duas são medidas porque respondem perguntas diferentes.
- **Trimestre só como coluna de outro release** (por exemplo, 1T26 numa tabela do release do 2T26) é recusado, mesmo quando o número está no trecho.
- **Comparativos são 12 itens.** Um item vale cerca de 8 pontos percentuais.
- **nt02: o juiz oscila.** O juiz marcou como sem suporte uma frase da v3-final que repete o valor de [3] (R$ 3.872.617 mil), e esse valor está no trecho. Em repetições com os mesmos trechos, o veredito mudou entre fiel e não fiel. Ver [`2026-12-08-b54a277-diag-nt02-repeticao.json`](backend/eval/results/2026-12-08-b54a277-diag-nt02-repeticao.json). Por isso a fidelidade da v3-final é 25/26, e não 26/26.

<!-- fonte: backend/eval/results/2026-12-08-b54a277-v3-final.md (erros) e 2026-12-08-b54a277-diag-nt02-repeticao.json (repetições do juiz) -->

**Como rodar.** Tudo sai de `backend/`. A avaliação grava em `backend/eval/results/`, nunca em `ask_logs`, e não usa o orçamento da demo.

```bash
uv run python -m eval.gerar_conjunto --seed 42                      # gera o conjunto (banco local)
uv run python -m eval.rodar --tag v2-respostas --limiar 0.68 --top-k 8
uv run python -m eval.rodar --tag teste --itens re01,nd13 --sem-juiz  # só alguns itens, sem juiz
uv run python -m eval.rodar --reavaliar <rodada.json>               # recalcula o medidor, sem flash
uv run python -m eval.varrer                                        # varredura de limiar e top-k
```

O teto da avaliação é `EVAL_BUDGET_USD` (padrão 1,00). Ele é contado em `backend/eval/.gastos.json` e para antes de estourar.

## Roadmap

- **v2: avaliação** (concluída, ver [Avaliação](#avaliação)): conjunto de 40 perguntas, juiz LLM, varredura de limiar e top-k, respostas mais curtas e recusa antecipada de empresa fora da base.
- **v3: comparações, filtro por empresa e medidor** (concluída, ver [Avaliação](#avaliação)). A busca híbrida foi medida e não adotada.
- **Próximos passos, sem data:**
  - Chunking de tabela com o cabeçalho repetido em cada trecho, para que a unidade e as colunas acompanhem os números (caso do nt08).
  - Tratar trimestres que aparecem só como coluna de outro release.
  - Mais releases na base.

---

## Para desenvolver

Esta seção é para quem quer rodar o projeto, ingerir releases ou fazer deploy.

### Subir com Docker Compose

1. Copie o arquivo de exemplo e preencha as variáveis:

   ```bash
   cp .env.example .env
   ```

   Defina `POSTGRES_PASSWORD`. As chaves `GEMINI_API_KEY` e `DEEPSEEK_API_KEY` são necessárias só para as etapas de ingestão e geração.

2. Suba os serviços:

   ```bash
   docker compose up -d --build
   ```

   O serviço `db` sobe com healthcheck (`pg_isready`). Depois o `api` roda `alembic upgrade head` e inicia o uvicorn.

3. Confira a API:

   ```bash
   curl http://localhost:8000/health
   # {"status":"ok"}
   ```

O banco fica exposto no host na porta **5433** (para não colidir com um Postgres local na 5432).

### Rodar sem Docker

Com o banco do compose de pé, e as variáveis `POSTGRES_*` do `.env` apontando para `localhost:5433` (já são os valores do `.env.example`):

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn ridar.api.main:app --reload
```

### Perguntas (`POST /ask`)

```bash
curl -s localhost:8000/ask -H 'Content-Type: application/json' \
  -d '{"question": "Qual a receita líquida da WEG no 3T26?", "ticker": "WEGE3", "quarter": "3T26"}'
```

Resposta com citação de página. Sem resposta na base, recusa com o motivo (`no_relevant_context`, `quarter_not_in_base`, `company_not_in_base`, `out_of_scope`). Não dá opinião nem recomendação de investimento.

Precisa de `GEMINI_API_KEY` (embedding da pergunta) e `DEEPSEEK_API_KEY` (geração, com o raciocínio desligado). Cada pergunta é registrada na tabela `ask_logs`, sem a resposta completa.

Limite de similaridade: `RAG_MIN_SIMILARITY`, padrão `0.68`, aplicado sobre o 1º trecho. Se nenhum trecho passa, a resposta é recusada sem chamar o DeepSeek. `RAG_TOP_K` (padrão 8) define quantos trechos são recuperados.

### Testes

```bash
cd backend
uv run ruff check .
uv run mypy
uv run pytest
```

Os testes unitários não precisam de banco nem de rede: o download usa respx, o Gemini é substituído por um fake, e os PDFs são gerados no próprio teste.

Os testes de integração sobem um Postgres com pgvector descartável via Testcontainers. Precisa de Docker. Sem Docker, eles são pulados com aviso, e os unitários rodam normalmente. No CI, o job backend levou 45 s com Testcontainers, contra 59 s com o service container (aba Actions, PR #21).

Para usar o banco do compose em vez do container (mais rápido no dia a dia), defina as variáveis `RIDAR_TEST_PG_*` antes de rodar. O banco precisa terminar em `_test`:

```bash
export RIDAR_TEST_PG_HOST=localhost RIDAR_TEST_PG_PORT=5433 RIDAR_TEST_PG_DB=ridar_test
export RIDAR_TEST_PG_USER=ridar RIDAR_TEST_PG_PASSWORD="$POSTGRES_PASSWORD"
uv run pytest
```

### Ingestão

O catálogo fica em `backend/data/sources.yaml`. Cada entrada tem a URL oficial do release, e a ingestão confere se o trimestre da primeira página bate com o catálogo. Os PDFs são baixados para `backend/data/pdfs/`, que não vai para o git.

A extração usa o [docling](https://github.com/docling-project/docling) (versão fixada em 2.156.0), com OCR desligado e reconhecimento de tabelas ligado. O docling e o pdfplumber ficam só no grupo `ingest` do `uv`: não entram na imagem Docker da API.

```bash
cd backend
# Baixa, extrai e faz chunking, sem gravar no banco nem chamar o Gemini
uv run --group ingest python -m ridar.ingest --ticker WEGE3 --dry-run

# Ingestão real: grava documentos e chunks e gera os embeddings (precisa de GEMINI_API_KEY)
uv run --group ingest python -m ridar.ingest --ticker WEGE3

# Reprocessa mesmo um documento já embedado: apaga e recria os chunks
uv run --group ingest python -m ridar.ingest --ticker WEGE3 --force

# Não baixa: usa o PDF já salvo em backend/data/pdfs/<ticker>_<trimestre>.pdf
uv run --group ingest python -m ridar.ingest --ticker MGLU3 --local
```

`--local` existe para releases que o site de RI bloqueia para download automatizado (Magalu e Itaú, por exemplo). Baixe o PDF pelo navegador e salve com o nome padrão, ex.: `backend/data/pdfs/MGLU3_2T26.pdf`. A ingestão falha se o arquivo não existir ou não começar com `%PDF`. A URL do catálogo continua sendo a origem do documento.

A checagem de trimestre segue esta ordem, e o primeiro passo que achar um trimestre decide:

1. texto da página 1 extraído pelo docling;
2. texto da página 1 lido pelo pdfplumber (a capa às vezes não vira texto no docling, porque o OCR fica desligado);
3. só se nada foi achado acima, texto das páginas 2 e 3 pelo docling.

Reconhece `3T26`, `3T 2026`, `3° Trimestre de 2026`, `3º trimestre de 2026` e `terceiro trimestre de 2026`. Se o trimestre encontrado for diferente do catálogo, o documento falha.

A ingestão é idempotente: um PDF já embedado (mesmo sha256, extraído pelo mesmo extrator) é pulado. Se o extrator mudar de versão, o documento é reprocessado sem precisar de `--force`. Se a execução for interrompida, a próxima retoma só os chunks sem embedding. Os limites de ritmo do Gemini ficam em `GEMINI_RPM`, `GEMINI_TPM` e `GEMINI_RPD`.

Tabelas viram trechos próprios, com seção, título, unidade e cabeçalho de colunas no topo; cada linha sai como `rótulo | coluna: valor`. Os números ficam como estão no PDF. A unidade (`R$ mil`, `R$ milhões`, `R$ bilhões`) vem da legenda da tabela, do cabeçalho ou do texto logo acima dela na mesma página; quando não há nenhuma, o campo fica vazio.

Colunas de variação recebem o nome do período: `AH%` e `Δ%` como antes; `Var(%)` (e `Var.(%)`, `Var %`) vira `Var% 2T26 vs 2T25`, com os dois períodos à esquerda. `AV%`, `A.V.(%)` e `Part(%)` são participação do período à esquerda, não variação. Se os dois períodos à esquerda não forem identificados com segurança, o nome original fica.

Intervalo de páginas: o catálogo aceita `first_page` e `last_page` (base 1, inclusivo) por documento. Sem eles, vale o PDF inteiro. Os números de página das citações são os do PDF original. Mudar o intervalo faz a ingestão reprocessar o documento sem `--force`, porque o intervalo entra no nome do extrator gravado.

Limitação conhecida: tabelas cujo cabeçalho é numérico (por exemplo `16.690 | 20.937`, em alguns releases da Petrobras) saem sem nome de coluna e sem unidade. Não foi corrigido.

### Frontend

Página única em `frontend/`: faz a pergunta, mostra a resposta com marcadores `[n]` clicáveis e um cartão por fonte, com link para o PDF na página citada. Recusas têm mensagem própria por motivo. O frontend lê `GET /catalog` (empresas e trimestres já embedados) para preencher os filtros.

Para rodar, com a API no ar em `localhost:8000`:

```bash
cd frontend
npm ci
npm run dev        # http://localhost:5173
```

- `VITE_API_URL` aponta para a API (padrão `http://localhost:8000`).
- `VITE_SITE_URL` (opcional) torna absoluta a URL da og:image; sem ela, a imagem sai relativa. Detalhes em `frontend/.env.example`.
- `CORS_ORIGINS` no backend libera as origens do frontend (padrão `http://localhost:5173`).
- `npm test` roda os testes (Vitest + Testing Library); `npm run lint`, `npm run typecheck` e `npm run build` completam os checks.

Terminal em três colunas (cobertura, resposta, fontes), com a resposta da WEG/3T26 e a tabela citada realçada. Nas tabelas, a fonte mostra por padrão só o período citado, o comparável e a Δ%; "+ linhas do trecho" abre as demais colunas. O KPI e o cabeçalho da tabela exibem a unidade gravada na ingestão quando o valor não é percentual.

Celular (390 px): a cobertura vira fila de chips e as colunas empilham.

![Resposta no celular, 390 px](docs/terminal-mobile-390.png)

Outras telas: recusa com motivo e log de similaridade ([docs/terminal-recusa-1440.png](docs/terminal-recusa-1440.png)) e estado vazio com consultas sugeridas e matriz de cobertura ([docs/terminal-vazio-1440.png](docs/terminal-vazio-1440.png)).

### Produção

#### Banco

- Banco: Neon, região AWS sa-east-1 (São Paulo), PostgreSQL 18.7, pgvector 0.8.7. A mesma versão do banco local.
- Duas conexões, definidas por variável de ambiente (nunca no código ou no Git):
  - `NEON_DATABASE_URL`: conexão direta, com o dono do banco. Usada para migrações e carga.
  - `NEON_API_URL_POOLED`: pooler, com o papel `ridar_api`. Usada pela API em produção.
- Migrações: `DATABASE_URL="$NEON_DATABASE_URL" uv run alembic upgrade head` (em `backend/`). Sem `DATABASE_URL`, o Alembic usa `POSTGRES_*`.
- Carga da base (só `companies`, `documents` e `chunks`; `ask_logs` não vai): `NEON_DATABASE_URL=... backend/scripts/carregar_producao.sh`. O script pede confirmação antes de apagar o conteúdo do destino, faz a carga em uma transação e não imprime a URL. Precisa do serviço `db` do compose rodando.

#### API em produção

- API em https://ridar-api.vercel.app. Hospedagem: Vercel, plano Hobby (gratuito, sem faturamento). A função Python é o próprio `backend/`, com `app` em `ridar/api/main.py` (`[tool.vercel]` no `pyproject.toml`). Configuração em `backend/vercel.json`: região `gru1` (São Paulo, junto do Neon), `maxDuration` de 60 s e exclusão de `tests/`, `data/pdfs/`, `scripts/` e `migrations/` do bundle. A exclusão de `data/pdfs/` deixou de ser `data/` inteiro no PR #19, para que o `empresas_b3.yaml` vá junto com a função.
- Banco: a função usa a URL pooled do Neon com o papel `ridar_api`, nunca a do dono. Engine com pool pequeno (`pool_size=1`, `max_overflow=2`) e `prepare_threshold=None`, porque o pooler é PgBouncer em modo transação.
- Segredos: só nas variáveis de ambiente do projeto no Vercel, do tipo sensível: `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`, `DATABASE_URL` (valor da `NEON_API_URL_POOLED`). Não há segredo em `vercel.json`, no código ou no Git.
- Variáveis de produção além das padrões: `TRUST_PROXY=true`, `DEEPSEEK_BUDGET_USD=1.90`, `CORS_ORIGINS` com a origem do frontend.

Medido em produção (1 amostra por medida, em 2026-12-08; não é benchmark):

- **Região:** a função roda em `gru1` (o `x-vercel-id` das respostas começa com `gru1::gru1::`).
- **Latência a frio:** `/health` levou 4,06 s após cerca de 10 min parado. Não medi o `/ask` a frio separadamente: a chamada a `/health` já aqueceu a instância.
- **Latência a quente:** `/health` entre 0,13 e 0,15 s; `/ask` com recusa por trimestre (sem provedor) entre 0,18 e 0,23 s.
- **Pergunta real (receita líquida da WEG, 3T26):** respondida com 5 citações (3T26, páginas 1, 5 e 10), similaridade do 1º trecho 0,757. Latência total 2,6 s (embedding 388 ms, busca 60 ms, LLM 1436 ms) e 5,9 s no total da requisição HTTP.
- **Custo dessa pergunta:** US$ 0,000187 (entrada de 4929 tokens, sendo 4736 do cache; saída de 84), gravado em `ask_logs`.
- **Rate limit:** a 11ª pergunta em 10 min do mesmo IP retornou 429 com `Retry-After`, mesmo com `X-Forwarded-For` falso em cada uma. O IP usado foi o real.
- **Cache:** 9 de 10 repetições da mesma pergunta voltaram com `cached: true`, sem custo.
- **Build:** instalação de dependências em 7 s, com 30 MB de cache. `docling` e `pdfplumber` não entram no build.

Como os limites se comportam em serverless:

- **Teto diário e orçamento** vêm do banco (`ask_logs`), então valem para todas as cópias da função.
- **Limite por IP e cache** ficam em memória de cada cópia. Se o Vercel tiver mais de uma cópia ativa, cada uma tem o seu contador: o limite real por IP pode ser maior que 10 a cada 10 min. O teto diário e o orçamento continuam valendo globalmente.
- **Orçamento de US$ 1,90 (e não 2,00):** a reserva de cada pergunta no pior caso custa cerca de US$ 0,0097. Com cópias concorrentes, cada uma reserva sem ver a reserva da outra. Com US$ 0,10 de folga, cabem cerca de 10 perguntas simultâneas no pior caso antes de passar de US$ 2,00.
- **IP:** `X-Forwarded-For` só é lido com `TRUST_PROXY=true`, e usa o último valor. Vercel sobrescreve esse cabeçalho quando há proxy na frente.

#### Frontend

- Hospedagem: Vercel, plano Hobby. Segundo projeto do repositório, com Root Directory `frontend` (preset Vite). A demo está em https://ridar-demo.vercel.app e chama a API em https://ridar-api.vercel.app.
- Variáveis de build públicas (nenhuma é segredo):
  - `VITE_API_URL`: URL da API, sem barra no fim. Sem ela, o build aponta para `http://localhost:8000`.
  - `VITE_SITE_URL`: URL da demo, usada para tornar absoluta a `og:image`. Sem ela, o caminho fica relativo.
- Sem `vercel.json` no frontend: a aplicação não tem rotas no cliente.
- CORS: a API aceita só a origem da demo, definida em `CORS_ORIGINS` no projeto da API.

Medido em produção (2026-12-08, uma amostra por medida):

- Preflight `OPTIONS /ask` com `Origin: https://ridar-demo.vercel.app`: 200, com `Access-Control-Allow-Origin` igual à origem da demo.
- Preflight com outra origem: 400, sem cabeçalho `Access-Control-Allow-Origin`.
- Pergunta real pelo site (receita líquida da WEG, 3T26): respondida com citações. Latência registrada pela API: 2,0 s no total (embedding 398 ms, busca 63 ms, LLM 1538 ms). Custo de US$ 0,000187, gravado em `ask_logs`.
- Gasto total registrado em `ask_logs` após essa pergunta: US$ 0,002306, em 12 linhas.

#### Limites da demo

A demo pública tem quatro proteções, todas configuráveis por variável de ambiente:

- **Por IP**: `RATE_LIMIT_PER_IP=10` perguntas a cada `RATE_LIMIT_WINDOW_S=600` s, em memória. Excedeu: HTTP 429 com `{"refusal_reason": "rate_limited", "retry_after_s": N}` e cabeçalho `Retry-After`. Com `TRUST_PROXY=true` (atrás da Vercel), o IP é o último valor do `X-Forwarded-For`; sem isso, é o IP da conexão. O IP não é gravado em banco nem em log, e o log de acesso do uvicorn fica desligado (`--no-access-log`).
- **Diário**: `DAILY_ASK_LIMIT=300` perguntas por dia (fuso America/Sao_Paulo) que chegaram a chamar o embedding ou o LLM. Atingido: recusa `daily_limit` sem chamar provedor.
- **Orçamento**: `DEEPSEEK_BUDGET_USD=2.00` no total, acumulado. Cada chamada grava tokens (com e sem cache) e `cost_usd` em `ask_logs`. Antes de chamar o DeepSeek, a API reserva o pior caso: a entrada estimada (caracteres x 0,6, acima do maior valor medido nas rodadas de eval, 0,52 token por caractere) e a saída máxima, em todas as tentativas. Não há teto de contexto na reserva. Se o gasto somado mais a reserva passar do orçamento, recusa `budget_exhausted`. O gasto de chamadas que falham também é registrado.
- **Cache**: respostas do modelo ficam em memória por 24 h (`CACHE_MAX=200`), com chave na pergunta normalizada, ticker, trimestre e versão do prompt. Resposta do cache traz `cached: true` e não gera gasto nem conta no limite diário. Recusas antecipadas e erros não entram no cache.

Preços usados (deepseek-flash, USD por milhão de tokens, horário de pico, o mais caro): entrada sem cache 0,30; entrada com cache 0,006; saída 1,20. Fonte: [página oficial de preços do DeepSeek](https://api-docs.deepseek.com/quick_start/pricing), consultada em 2026-12-08. Fora do pico o preço é metade; usar o pico deixa a reserva folgada. Se a página mudar, ajuste as três variáveis `DEEPSEEK_PRICE_*`.

Limitações: os limites e o orçamento vivem na memória do processo, então valem para uma instância só. O teto de contexto precisa ser maior que o prompt real (medido em cerca de 5 mil tokens com 8 trechos).
