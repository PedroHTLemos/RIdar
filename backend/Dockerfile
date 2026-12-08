FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependências primeiro, para aproveitar o cache de camadas.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Só o código da aplicação entra na imagem. data/ (inclusive PDFs) fica de fora.
COPY alembic.ini ./
COPY migrations ./migrations
COPY ridar ./ridar

EXPOSE 8000

CMD ["uvicorn", "ridar.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
