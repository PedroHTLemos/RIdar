"""Comparações no /ask contra Postgres real (etapa 9e). Gemini e DeepSeek são falsos."""

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from ridar.clients.deepseek import MAX_OUTPUT_TOKENS, LLMReply
from ridar.db.models import AskLog, Chunk, Document
from ridar.rag.budget import Prices, worst_case_usd
from ridar.rag.service import (
    MAX_LLM_ATTEMPTS,
    DemoGuard,
    LadoResultado,
    ask,
    tokens_estimados,
)

MODEL = "gemini-embedding-001@1536"
DIMS = 1536
ESPERA_NAO = '{"answer": null, "refused": true, "reason": "no_relevant_context", "cited": []}'


def unit(index: int) -> list[float]:
    vector = [0.0] * DIMS
    vector[index] = 1.0
    return vector


class FakeEmbedder:
    def embed_query(self, text: str) -> list[float]:
        return unit(0)


class FakeLLM:
    model = "deepseek-flash"

    def __init__(self, content: str) -> None:
        self.content = content
        self.calls = 0
        self.messages: list[dict[str, str]] = []

    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply:
        self.calls += 1
        self.messages = messages
        return LLMReply(
            content=self.content, input_tokens=900, output_tokens=40, cache_hit_tokens=0
        )


class GateEspiao:
    """Registra o valor reservado e deixa a chamada passar."""

    def __init__(self) -> None:
        self.reservado: list[float] = []

    @contextmanager
    def hold(self, amount_usd: float, spent_usd):  # type: ignore[no-untyped-def]
        self.reservado.append(amount_usd)
        yield True


PRECOS = Prices(input_per_m=1.0, cached_per_m=0.1, output_per_m=2.0)


def _document(session: Session, ticker: str, quarter: int, sha: str) -> Document:
    doc = Document(
        ticker=ticker,
        quarter_label=f"{quarter}T26",
        fiscal_year=2026,
        fiscal_quarter=quarter,
        published_at=dt.date(2026, 10, 21),
        source_url=f"https://files.example.invalid/{ticker.lower()}-{quarter}t26.pdf",
        sha256=sha * 64,
        status="embedded",
    )
    session.add(doc)
    session.flush()
    return doc


def _chunk(doc: Document, index: int, content: str, page: int = 1) -> Chunk:
    return Chunk(
        document_id=doc.id,
        ticker=doc.ticker,
        fiscal_year=2026,
        fiscal_quarter=doc.fiscal_quarter,
        page=page,
        kind="table",
        chunk_index=index,
        content=content,
        token_count=10,
        embedding=unit(0),
        embedding_model=MODEL,
    )


@pytest.fixture
def base(engine: Engine) -> Iterator[Engine]:
    """WEG 2T26 e 3T26 (receita em trechos com o vetor da pergunta) e Magalu 3T26."""
    with Session(engine) as session, session.begin():
        weg2 = _document(session, "WEGE3", 2, "a")
        weg3 = _document(session, "WEGE3", 3, "b")
        mglu3 = _document(session, "MGLU3", 3, "c")
        session.add_all(
            [
                _chunk(weg2, 0, "Receita Operacional Líquida | 2T26: 10.143,6 milhões"),
                _chunk(weg3, 0, "Receita Operacional Líquida | 3T26: 10.860,8 milhões"),
                _chunk(mglu3, 0, "Receita Líquida | 3T26: 8.943,6 milhões"),
            ]
        )
    yield engine


def _run(engine: Engine, question: str, llm: FakeLLM, **overrides: object):  # type: ignore[no-untyped-def]
    kwargs: dict[str, object] = {
        "ticker": None,
        "quarter": None,
        "embedder": FakeEmbedder(),
        "llm": llm,
        "embedding_model": MODEL,
        "top_k": 8,
        "top_k_lado": 8,
        "min_similarity": 0.68,
    }
    kwargs.update(overrides)
    return ask(question, engine=engine, **kwargs)  # type: ignore[arg-type]


def _ultimo_log(engine: Engine) -> AskLog:
    with Session(engine) as session:
        return session.scalars(select(AskLog).order_by(AskLog.id.desc())).first()  # type: ignore[return-value]


def test_comparacao_entre_trimestres_responde_com_um_lado_por_trimestre(base: Engine) -> None:
    llm = FakeLLM(
        '{"answer": "WEGE3 · 2T26: R$ 10.143,6 milhões [1]. '
        'WEGE3 · 3T26: R$ 10.860,8 milhões [2].", "refused": false, "reason": null, '
        '"cited": [1, 2]}'
    )
    outcome = _run(base, "Qual foi a receita da WEG no 2T26 e no 3T26?", llm)
    assert outcome.refused is False
    assert [(c.n, c.quarter) for c in outcome.citations] == [(1, "2T26"), (2, "3T26")]
    assert outcome.lados == [
        LadoResultado("WEGE3", "2T26", True),
        LadoResultado("WEGE3", "3T26", True),
    ]
    assert "## WEGE3 · 2T26" in llm.messages[1]["content"]
    log = _ultimo_log(base)
    assert log.ticker == "WEGE3"
    assert log.quarter == "2T26,3T26"
    assert log.prompt_version == "v6-2026-12"


def test_lado_fora_da_base_vai_como_ausente_e_o_modelo_e_avisado(base: Engine) -> None:
    llm = FakeLLM(
        '{"answer": "WEGE3 · 2T26: R$ 10.143,6 milhões [1]. A Natura não está na base.", '
        '"refused": false, "reason": null, "cited": [1]}'
    )
    outcome = _run(base, "Compare a receita da WEG com a da Natura no 2T26.", llm)
    assert outcome.refused is False
    assert outcome.lados == [
        LadoResultado("WEGE3", "2T26", True),
        LadoResultado("NATU3", "2T26", False),
    ]
    assert "Lados sem trecho na base: NATU3 · 2T26." in llm.messages[1]["content"]


def test_comparacao_sem_nenhum_lado_na_base_recusa_com_o_motivo_de_hoje(base: Engine) -> None:
    llm = FakeLLM(ESPERA_NAO)
    outcome = _run(base, "Compare a receita da Natura com a da Vivo no 2T26.", llm)
    assert outcome.refused is True
    assert outcome.refusal_reason == "company_not_in_base"
    assert llm.calls == 0


def test_comparacao_so_com_trimestres_fora_da_base_recusa_por_trimestre(base: Engine) -> None:
    llm = FakeLLM(ESPERA_NAO)
    outcome = _run(base, "Compare a receita da WEG no 1T20 e no 2T20.", llm)
    assert outcome.refusal_reason == "quarter_not_in_base"
    assert llm.calls == 0


def test_pergunta_simples_nao_ganha_lados(base: Engine) -> None:
    llm = FakeLLM(
        '{"answer": "A receita foi R$ 10.860,8 milhões [1].", '
        '"refused": false, "reason": null, "cited": [1]}'
    )
    outcome = _run(base, "Qual a receita da WEG no 3T26?", llm)
    assert outcome.lados is None
    assert outcome.refused is False


def test_orcamento_reserva_pelo_numero_real_de_trechos(base: Engine) -> None:
    llm = FakeLLM(
        '{"answer": "A receita foi R$ 10.860,8 milhões [1].", '
        '"refused": false, "reason": null, "cited": [1]}'
    )
    gate = GateEspiao()
    guard = DemoGuard(
        daily_limit=100,
        gate=gate,  # type: ignore[arg-type]
        prices=PRECOS,
        max_input_tokens=12000,
    )
    _run(base, "Qual a receita da WEG no 3T26?", llm, guard=guard)
    esperado = worst_case_usd(
        PRECOS,
        min(12000, tokens_estimados(llm.messages)),
        MAX_OUTPUT_TOKENS,
        MAX_LLM_ATTEMPTS,
    )
    assert gate.reservado == [pytest.approx(esperado)]
    assert gate.reservado[0] < worst_case_usd(PRECOS, 12000, MAX_OUTPUT_TOKENS, MAX_LLM_ATTEMPTS)


def test_reserva_cresce_com_mais_trechos(base: Engine) -> None:
    llm_um = FakeLLM('{"answer": "x [1].", "refused": false, "reason": null, "cited": [1]}')
    llm_dois = FakeLLM(
        '{"answer": "WEGE3 · 2T26: x [1]. WEGE3 · 3T26: y [2].", '
        '"refused": false, "reason": null, "cited": [1, 2]}'
    )
    gate_um, gate_dois = GateEspiao(), GateEspiao()
    _run(
        base,
        "Qual a receita da WEG no 3T26?",
        llm_um,
        guard=DemoGuard(daily_limit=100, gate=gate_um, prices=PRECOS, max_input_tokens=12000),  # type: ignore[arg-type]
    )
    _run(
        base,
        "Qual foi a receita da WEG no 2T26 e no 3T26?",
        llm_dois,
        guard=DemoGuard(daily_limit=100, gate=gate_dois, prices=PRECOS, max_input_tokens=12000),  # type: ignore[arg-type]
    )
    assert gate_dois.reservado[0] > gate_um.reservado[0]


def test_contrato_da_api_mostra_os_lados_da_comparacao(base: Engine) -> None:
    from fastapi.testclient import TestClient

    from ridar.api.deps import get_embedder, get_llm
    from ridar.api.main import app
    from ridar.core.db import get_engine

    llm = FakeLLM(
        '{"answer": "WEGE3 · 2T26: R$ 10.143,6 milhões [1].", '
        '"refused": false, "reason": null, "cited": [1]}'
    )
    app.dependency_overrides[get_engine] = lambda: base
    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder()
    app.dependency_overrides[get_llm] = lambda: llm
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/ask",
                json={"question": "Compare a WEG com a Natura no 2T26."},
            )
    finally:
        app.dependency_overrides.clear()
    body = resp.json()
    assert resp.status_code == 200
    assert body["lados"] == [
        {"ticker": "WEGE3", "trimestre": "2T26", "presente": True},
        {"ticker": "NATU3", "trimestre": "2T26", "presente": False},
    ]
