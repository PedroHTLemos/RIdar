from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent

POSTGRES_FIELDS = ("POSTGRES_HOST", "POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")


def _parse_database_url(raw: str) -> URL:
    """Converte DATABASE_URL para o driver psycopg do SQLAlchemy.

    O erro nunca carrega o texto da URL: ela tem senha, e o SQLAlchemy a repete nas mensagens.
    """
    try:
        url = make_url(raw)
    except Exception:
        raise ValueError("DATABASE_URL não é uma URL PostgreSQL válida") from None
    if url.drivername in ("postgresql", "postgres"):
        return url.set(drivername="postgresql+psycopg")
    if url.drivername == "postgresql+psycopg":
        return url
    raise ValueError("DATABASE_URL deve usar o esquema postgresql://")


class Settings(BaseSettings):
    """Configuração lida de variáveis de ambiente (e de um .env na raiz ou em backend/).

    Segredos ficam em SecretStr para não aparecerem em repr, logs ou tracebacks.

    Banco: DATABASE_URL (URL completa, com sslmode) tem precedência. Sem ela, usa-se
    POSTGRES_* como antes. Chaves desconhecidas (ex.: NEON_*) são ignoradas.
    """

    model_config = SettingsConfigDict(
        env_file=(REPO_DIR / ".env", BACKEND_DIR / ".env"),
        extra="ignore",
    )

    database_url_env: SecretStr | None = Field(default=None, validation_alias="DATABASE_URL")
    postgres_host: str | None = None
    postgres_port: int = 5432
    postgres_user: str | None = None
    postgres_password: SecretStr | None = None
    postgres_db: str | None = None

    gemini_api_key: SecretStr | None = None
    deepseek_api_key: SecretStr | None = None

    gemini_embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 1536
    # Limites conservadores do nível gratuito (requisições/min, tokens/min, requisições/dia).
    gemini_rpm: int = 100
    gemini_tpm: int = 30000
    gemini_rpd: int = 1000
    # "item": cada texto do lote conta no RPM e no RPD (padrão, conservador: a documentação
    # não diz como lotes são contados). "request": o lote inteiro conta como uma requisição.
    gemini_count_mode: Literal["item", "request"] = "item"
    gemini_batch_size: int = Field(default=25, ge=1, le=100)

    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"

    # Busca do /ask. O limite vale para o 1º trecho. 0.68 veio de 5 perguntas de teste
    # (ver README); será recalibrado na v2.
    rag_top_k: int = 8
    rag_min_similarity: float = 0.68
    # Busca híbrida (ridar/rag/search.py). "vetorial" é o padrão: o full-text só roda com
    # SEARCH_MODE=hibrida, depois que a migração 0005 estiver no banco. Pool e k_rrf da fusão.
    search_mode: Literal["vetorial", "hibrida"] = "vetorial"
    search_pool: int = Field(default=40, ge=1)
    search_rrf_k: int = Field(default=60, ge=1)

    log_level: str = "INFO"

    # Demo pública: limites e orçamento. Ver README ("Limites da demo").
    rate_limit_per_ip: int = 10
    rate_limit_window_s: int = 600
    # Atrás do Cloud Run: o IP do cliente vem do X-Forwarded-For. Sem isto, é o IP da conexão.
    trust_proxy: bool = False
    daily_ask_limit: int = 300
    # Gasto total acumulado no DeepSeek (não por dia), em USD.
    deepseek_budget_usd: float = 2.0
    # Preços do deepseek-flash em USD por milhão de tokens, no horário de pico (o mais caro).
    # Fonte: https://api-docs.deepseek.com/quick_start/pricing, consultada em 2026-12-08.
    deepseek_price_input_per_m: float = 0.3
    deepseek_price_input_cached_per_m: float = 0.006
    deepseek_price_output_per_m: float = 1.2
    # Teto de tokens de entrada por chamada, usado só para reservar orçamento antes da chamada.
    deepseek_max_context_tokens: int = 12000
    # Avaliação offline (backend/eval): modelo do gerador e orçamento próprio, separado da demo.
    # Preços: pico de deepseek-v4-pro, página oficial de preços do DeepSeek (2026-12-08).
    eval_model: str = "deepseek-v4-pro"
    eval_price_input_per_m: float = 1.32
    eval_price_input_cached_per_m: float = 0.044
    eval_price_output_per_m: float = 3.96
    eval_budget_usd: float = 1.0
    eval_max_input_tokens: int = 4000
    cache_max: int = 200
    cache_ttl_s: int = 86400

    @model_validator(mode="after")
    def _check_database_config(self) -> Self:
        if self.database_url_env is not None:
            _parse_database_url(self.database_url_env.get_secret_value())
            return self
        missing = [
            name
            for name, value in (
                ("POSTGRES_HOST", self.postgres_host),
                ("POSTGRES_USER", self.postgres_user),
                ("POSTGRES_PASSWORD", self.postgres_password),
                ("POSTGRES_DB", self.postgres_db),
            )
            if value is None
        ]
        if missing:
            raise ValueError(f"defina DATABASE_URL ou {', '.join(POSTGRES_FIELDS)}")
        return self

    @property
    def database_url(self) -> URL:
        """URL do SQLAlchemy: DATABASE_URL se existir, senão montada de POSTGRES_*."""
        if self.database_url_env is not None:
            return _parse_database_url(self.database_url_env.get_secret_value())
        if (
            self.postgres_host is None
            or self.postgres_user is None
            or self.postgres_password is None
            or self.postgres_db is None
        ):
            raise ValueError("configuração do banco incompleta")
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


class CorsSettings(BaseSettings):
    """Origens do CORS, em classe própria: importar a API não exige as variáveis do banco."""

    model_config = SettingsConfigDict(
        env_file=(REPO_DIR / ".env", BACKEND_DIR / ".env"),
        extra="ignore",
    )

    # Origens liberadas, separadas por vírgula. Padrão: o Vite em desenvolvimento.
    cors_origins: str = "http://localhost:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
