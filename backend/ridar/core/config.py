from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Configuração lida de variáveis de ambiente (e de um .env na raiz ou em backend/).

    Segredos ficam em SecretStr para não aparecerem em repr, logs ou tracebacks.
    """

    model_config = SettingsConfigDict(
        env_file=(REPO_DIR / ".env", BACKEND_DIR / ".env"),
        extra="ignore",
    )

    postgres_host: str
    postgres_port: int = 5432
    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str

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

    log_level: str = "INFO"

    @property
    def database_url(self) -> URL:
        """URL do SQLAlchemy montada a partir das variáveis POSTGRES_*."""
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
    return Settings()  # type: ignore[call-arg]
