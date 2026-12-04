"""Catálogo da base: empresas e trimestres com documento embedado."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from ridar.api.schemas import CompanyOut
from ridar.core.db import get_engine
from ridar.db.models import Company, Document

router = APIRouter()


@router.get("/catalog", response_model=list[CompanyOut])
def catalog(engine: Annotated[Engine, Depends(get_engine)]) -> list[CompanyOut]:
    """Só entram documentos com status embedded: o que a pergunta consegue responder."""
    with Session(engine) as session:
        rows = session.execute(
            select(Company.ticker, Company.name, Document.quarter_label)
            .join(Document, Document.ticker == Company.ticker)
            .where(Document.status == "embedded")
            .order_by(Company.name, Document.fiscal_year, Document.fiscal_quarter)
        ).all()
    companies: dict[str, CompanyOut] = {}
    for ticker, name, quarter in rows:
        company = companies.setdefault(ticker, CompanyOut(ticker=ticker, name=name, quarters=[]))
        if quarter not in company.quarters:
            company.quarters.append(quarter)
    return list(companies.values())
