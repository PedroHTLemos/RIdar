from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.engine import Engine

from ridar.core.db import check_database, get_engine_if_configured

router = APIRouter()


@router.get("/health")
def health(engine: Annotated[Engine | None, Depends(get_engine_if_configured)]) -> JSONResponse:
    if engine is not None and check_database(engine):
        return JSONResponse({"status": "ok"})
    return JSONResponse({"status": "error"}, status_code=503)
