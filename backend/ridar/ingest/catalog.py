"""Catálogo de releases (backend/data/sources.yaml), validado com pydantic."""

import re
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Self
from urllib.parse import urlparse

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

QUARTER_LABEL_RE = re.compile(r"^([1-4])T(\d{2})$")


class CatalogError(ValueError):
    """Catálogo inválido: YAML malformado, campo fora da regra ou ticker desconhecido."""


class SourceEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    ticker: str = Field(min_length=1)
    fiscal_year: int = Field(ge=2000, le=2100)
    fiscal_quarter: int = Field(ge=1, le=4)
    quarter_label: str
    published_at: date
    source_url: str
    # Intervalo de páginas (base 1, inclusivo). Ausente: o documento inteiro.
    first_page: int = Field(default=1, ge=1)
    last_page: int | None = Field(default=None, ge=1)

    @property
    def page_range(self) -> tuple[int, int] | None:
        """(primeira, última) página a extrair, ou None para o documento inteiro."""
        if self.first_page == 1 and self.last_page is None:
            return None
        return (self.first_page, self.last_page if self.last_page is not None else 10**6)

    @field_validator("source_url")
    @classmethod
    def _must_be_https(cls, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("source_url deve ser uma URL https completa")
        return value

    @model_validator(mode="after")
    def _pages_in_order(self) -> Self:
        if self.last_page is not None and self.last_page < self.first_page:
            raise ValueError(
                f"last_page ({self.last_page}) não pode ser menor que first_page "
                f"({self.first_page})"
            )
        return self

    @model_validator(mode="after")
    def _label_matches_quarter(self) -> Self:
        match = QUARTER_LABEL_RE.match(self.quarter_label)
        if match is None:
            raise ValueError("quarter_label deve ter o formato 2T26")
        label_quarter, label_year = int(match[1]), 2000 + int(match[2])
        if label_quarter != self.fiscal_quarter or label_year != self.fiscal_year:
            raise ValueError(
                f"quarter_label {self.quarter_label} não bate com "
                f"fiscal_year={self.fiscal_year} e fiscal_quarter={self.fiscal_quarter}"
            )
        return self


class _Catalog(BaseModel):
    sources: list[SourceEntry] = Field(default_factory=list)


def load_catalog(path: Path) -> list[SourceEntry]:
    """Lê e valida o catálogo. Levanta CatalogError com a lista de problemas."""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise CatalogError(f"YAML inválido em {path.name}") from exc
    try:
        catalog = _Catalog.model_validate(raw)
    except ValidationError as exc:
        raise CatalogError(f"catálogo inválido: {exc.error_count()} erro(s)") from exc
    entries = catalog.sources
    _check_unique(entries)
    return entries


def check_known_tickers(entries: Iterable[SourceEntry], known: set[str]) -> None:
    """Garante que todo ticker do catálogo existe na tabela companies."""
    unknown = sorted({entry.ticker for entry in entries} - known)
    if unknown:
        raise CatalogError(f"tickers fora de companies: {', '.join(unknown)}")


def _check_unique(entries: list[SourceEntry]) -> None:
    seen: set[tuple[str, int, int]] = set()
    for entry in entries:
        key = (entry.ticker, entry.fiscal_year, entry.fiscal_quarter)
        if key in seen:
            raise CatalogError(f"entrada duplicada: {entry.ticker} {entry.quarter_label}")
        seen.add(key)
