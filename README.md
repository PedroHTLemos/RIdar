# RIdar

Assistente RAG (busca com geração aumentada) que responde perguntas sobre releases de resultados trimestrais de empresas da B3 — WEG (WEGE3), Magazine Luiza (MGLU3), Itaú Unibanco (ITUB4) e Petrobras (PETR4). Cada resposta cita o documento e a página de origem, e o sistema recusa responder quando a informação não está na base.

> **Aviso:** este projeto é um portfólio técnico. Não é recomendação de investimento, nem análise de compra ou venda de ativos.

## Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, pydantic-settings, structlog. Dependências gerenciadas com [uv](https://docs.astral.sh/uv/) (`uv.lock` versionado).
- **Banco:** PostgreSQL 18 com pgvector 0.8.7 (imagem `pgvector/pgvector:0.8.7-pg18-trixie`).
- **Embeddings:** Gemini `gemini-embedding-001`, com 1536 dimensões.
- **Geração:** DeepSeek `deepseek-flash`, pela API compatível com OpenAI.
- **Qualidade:** ruff, mypy (strict), pytest, e CI no GitHub Actions.

Os PDFs dos releases não fazem parte do repositório. O catálogo de fontes fica em `backend/data/sources.yaml`.

## Subir com Docker Compose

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

## Rodar sem Docker

Com o banco do compose de pé, e as variáveis `POSTGRES_*` do `.env` apontando para `localhost:5433` (já são os valores do `.env.example`):

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn ridar.api.main:app --reload
```

## Rodar os testes

```bash
cd backend
uv run ruff check .
uv run mypy
uv run pytest
```

Os testes unitários não precisam de banco: o endpoint `/health` usa um engine mockado.
