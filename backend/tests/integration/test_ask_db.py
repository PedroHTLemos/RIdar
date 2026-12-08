"""Testes do /ask contra Postgres real. Gemini e DeepSeek são falsos e registram as chamadas."""

import datetime as dt
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from ridar.api.deps import get_embedder, get_llm
from ridar.clients.deepseek import LLMReply
from ridar.core.config import get_settings
from ridar.core.db import get_engine
from ridar.db.models import AskLog, Chunk, Document
from ridar.rag.service import ask

MODEL = "gemini-embedding-001@1536"
DIMS = 1536


def unit(index: int) -> list[float]:
    vector = [0.0] * DIMS
    vector[index] = 1.0
    return vector


def mixed(weight: float, index: int, other: int) -> list[float]:
    """Vetor unitário com cosseno 'weight' com unit(index)."""
    vector = [0.0] * DIMS
    vector[index] = weight
    vector[other] = (1 - weight**2) ** 0.5
    return vector


class FakeEmbedder:
    def __init__(self, vector: list[float]) -> None:
        self.vector = vector
        self.calls = 0

    def embed_query(self, text: str) -> list[float]:
        self.calls += 1
        return self.vector


class FakeLLM:
    model = "deepseek-flash"

    def __init__(self, *contents: str) -> None:
        self.contents = list(contents)
        self.calls = 0
        self.messages: list[dict[str, str]] = []

    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply:
        self.calls += 1
        self.messages = messages
        content = self.contents.pop(0) if len(self.contents) > 1 else self.contents[0]
        return LLMReply(content=content, input_tokens=900, output_tokens=40, cache_hit_tokens=512)


def _document(session: Session, quarter: int, sha: str, status: str = "embedded") -> Document:
    doc = Document(
        ticker="WEGE3",
        quarter_label=f"{quarter}T26",
        fiscal_year=2026,
        fiscal_quarter=quarter,
        published_at=dt.date(2026, 10, 21),
        source_url=f"https://files.example.invalid/weg-{quarter}t26.pdf",
        sha256=sha * 64,
        status=status,
    )
    session.add(doc)
    session.flush()
    return doc


def _chunk(doc: Document, index: int, content: str, vector: list[float], page: int = 1) -> Chunk:
    return Chunk(
        document_id=doc.id,
        ticker="WEGE3",
        fiscal_year=2026,
        fiscal_quarter=doc.fiscal_quarter,
        page=page,
        kind="table",
        chunk_index=index,
        content=content,
        token_count=10,
        embedding=vector,
        embedding_model=MODEL,
    )


@pytest.fixture
def base(engine: Engine) -> Iterator[Engine]:
    """Base com WEG 3T26 (receita em e0, outro conteúdo em e1) e 2T26 (receita idêntica)."""
    with Session(engine) as session, session.begin():
        doc3 = _document(session, 3, "a")
        doc2 = _document(session, 2, "b")
        session.add_all(
            [
                _chunk(doc3, 0, "Receita Operacional Líquida | 3T26: 10.860.809", unit(0)),
                _chunk(doc3, 1, "Mercado de energia comentado.", unit(1), page=2),
                _chunk(doc2, 0, "Receita Operacional Líquida | 2T26: 10.143.555", unit(0)),
            ]
        )
    yield engine


def _run(engine: Engine, question: str, **overrides: Any) -> Any:
    kwargs: dict[str, Any] = {
        "ticker": None,
        "quarter": None,
        "embedder": FakeEmbedder(unit(0)),
        "llm": FakeLLM(
            '{"answer": null, "refused": true, "reason": "no_relevant_context", "cited": []}'
        ),
        "embedding_model": MODEL,
        "top_k": 8,
        "min_similarity": 0.68,
    }
    kwargs.update(overrides)
    return ask(question, engine=engine, **kwargs)


def _logs(engine: Engine) -> list[AskLog]:
    with Session(engine) as session:
        return list(session.scalars(select(AskLog).order_by(AskLog.id)).all())


@pytest.mark.parametrize(
    ("question", "reason"),
    [
        ("Qual o EBITDA do Itaú no 3T26?", "company_not_in_base"),
        ("Qual a receita da WEG no 1T20?", "quarter_not_in_base"),
        ("Devo comprar ações da WEG?", "out_of_scope"),
    ],
)
def test_early_refusals_do_not_call_gemini_or_deepseek(
    base: Engine, question: str, reason: str
) -> None:
    embedder, llm = FakeEmbedder(unit(0)), FakeLLM("{}")

    outcome = _run(base, question, embedder=embedder, llm=llm)

    assert outcome.refused is True
    assert outcome.refusal_reason == reason
    assert outcome.citations == []
    assert outcome.retrieval is None
    assert embedder.calls == 0
    assert llm.calls == 0
    log = _logs(base)[-1]
    assert (log.refused, log.refusal_reason, log.retrieved_chunk_ids) == (True, reason, [])


def test_metadata_filter_runs_before_similarity(base: Engine) -> None:
    # Um chunk de 2T26 tem o mesmo vetor da pergunta; ele não pode vencer um 3T26 pior.
    with Session(base) as session, session.begin():
        doc3 = session.scalars(select(Document).where(Document.fiscal_quarter == 3)).one()
        session.add(_chunk(doc3, 2, "Receita parcial, menos similar.", mixed(0.6, 0, 2)))
    llm = FakeLLM('{"answer": null, "refused": true, "reason": "no_relevant_context", "cited": []}')

    _run(base, "Qual a receita da WEG no 3T26?", llm=llm)

    log = _logs(base)[-1]
    assert log.quarter == "3T26"
    # Os três chunks de 3T26 entram; o de 2T26 (vetor idêntico) não aparece.
    assert len(log.retrieved_chunk_ids) == 3
    assert 3 not in log.retrieved_chunk_ids
    assert log.top_similarity == pytest.approx(1.0)


def test_similarity_limit_refuses_without_calling_llm(base: Engine) -> None:
    llm = FakeLLM("{}")

    outcome = _run(
        base,
        "Qual a receita da WEG no 3T26?",
        embedder=FakeEmbedder(mixed(0.6, 0, 2)),
        llm=llm,
        min_similarity=0.9,
    )

    assert outcome.refused is True
    assert outcome.refusal_reason == "no_relevant_context"
    assert llm.calls == 0
    assert _logs(base)[-1].top_similarity == pytest.approx(0.6)


def test_answer_with_citation_is_returned_and_logged(base: Engine) -> None:
    llm = FakeLLM(
        '{"answer": "A receita operacional líquida foi R$ 10.860.809 mil [1].", '
        '"refused": false, "reason": null, "cited": [1]}'
    )

    outcome = _run(base, "Qual a receita da WEG no 3T26?", llm=llm, min_similarity=0.5)

    assert outcome.refused is False
    assert outcome.answer == "A receita operacional líquida foi R$ 10.860.809 mil [1]."
    (citation,) = outcome.citations
    assert (citation.n, citation.ticker, citation.quarter, citation.page) == (1, "WEGE3", "3T26", 1)
    assert citation.source_url == "https://files.example.invalid/weg-3t26.pdf#page=1"
    assert citation.excerpt.startswith("Receita Operacional Líquida")
    assert citation.unit is None  # o chunk do fixture não traz a linha Unidade:
    assert outcome.usage.input_tokens == 900
    assert outcome.usage.cache_hit_tokens == 512
    assert outcome.retrieval is not None
    assert outcome.retrieval.top_k == 8
    assert outcome.retrieval.min_similarity == 0.5
    assert outcome.retrieval.retrieved >= 1
    assert outcome.retrieval.top_similarity == pytest.approx(1.0)
    assert outcome.latency.total >= outcome.latency.embed
    log = _logs(base)[-1]
    assert log.refused is False
    assert log.model == "deepseek-flash"
    assert log.prompt_version.startswith("v6")
    assert log.input_tokens == 900


def test_invalid_citations_are_removed_from_list_and_text(base: Engine) -> None:
    llm = FakeLLM(
        '{"answer": "Receita de R$ 10.860.809 mil [1] e outro dado [9].", "refused": false, '
        '"reason": null, "cited": [1, 9]}'
    )

    outcome = _run(base, "Qual a receita da WEG no 3T26?", llm=llm)

    assert [c.n for c in outcome.citations] == [1]
    assert outcome.answer == "Receita de R$ 10.860.809 mil [1] e outro dado."


def test_empty_model_reply_is_retried_once(base: Engine) -> None:
    llm = FakeLLM(
        "   ",
        '{"answer": "Receita de R$ 10.860.809 mil [1].", "refused": false, "reason": null, '
        '"cited": [1]}',
    )

    outcome = _run(base, "Qual a receita da WEG no 3T26?", llm=llm)

    assert llm.calls == 2
    assert outcome.refused is False
    assert outcome.usage.input_tokens == 1800


def test_model_refusal_keeps_its_reason(base: Engine) -> None:
    llm = FakeLLM(
        '{"answer": "Não posso opinar sobre investimentos.", "refused": true, '
        '"reason": "out_of_scope", "cited": []}'
    )

    outcome = _run(base, "Qual a receita da WEG no 3T26?", llm=llm)

    assert outcome.refused is True
    assert outcome.refusal_reason == "out_of_scope"
    assert outcome.answer == "Não posso opinar sobre investimentos."


def test_api_contract_and_validation(base: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    from ridar.api.main import create_app

    app = create_app()
    app.dependency_overrides[get_engine] = lambda: base
    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder(unit(0))
    app.dependency_overrides[get_llm] = lambda: FakeLLM(
        '{"answer": "A receita foi R$ 10.860.809 mil [1].", "refused": false, '
        '"reason": null, "cited": [1]}'
    )
    client = TestClient(app)

    ok = client.post(
        "/ask", json={"question": "Qual a receita?", "ticker": "WEGE3", "quarter": "3Q26"}
    )
    invalid = client.post("/ask", json={"question": "Qual a receita?", "quarter": "5T26"})
    short = client.post("/ask", json={"question": "ok"})

    assert ok.status_code == 200
    body = ok.json()
    assert set(body) == {
        "answer",
        "refused",
        "refusal_reason",
        "citations",
        "usage",
        "retrieval",
        "cached",
        "lados",  # novo na etapa 9e: null em pergunta simples
    }
    assert body["lados"] is None
    assert body["cached"] is False
    assert set(body["retrieval"]) == {"top_k", "retrieved", "top_similarity", "min_similarity"}
    assert body["refused"] is False
    assert body["citations"][0]["quarter"] == "3T26"
    assert set(body["usage"]["latency_ms"]) == {"embed", "search", "llm", "total"}
    assert invalid.status_code == 422
    assert short.status_code == 422


def test_api_without_deepseek_key_is_unavailable(
    base: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ridar.api.main import create_app

    # Variável vazia vale mais que o .env do repositório, que também tem a chave.
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    get_settings.cache_clear()
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: base
    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder(unit(0))

    response = TestClient(app).post("/ask", json={"question": "Qual a receita da WEG?"})

    assert response.status_code == 503


def test_similarity_gate_uses_the_first_excerpt_and_sends_all_hits(base: Engine) -> None:
    # 1º trecho acima do limite: o modelo recebe também o trecho pouco similar.
    llm = FakeLLM('{"answer": null, "refused": true, "reason": "no_relevant_context", "cited": []}')

    _run(base, "Qual a receita da WEG no 3T26?", llm=llm)

    user = llm.messages[1]["content"]
    assert "[1] WEGE3 · 3T26 · página 1" in user
    assert "[2] WEGE3 · 3T26 · página 2" in user


ANSWER = (
    '{"answer": "A receita foi R$ 10.860.809 mil [1].", '
    '"refused": false, "reason": null, "cited": [1]}'
)


class FailingLLM:
    model = "deepseek-flash"

    def complete_json(self, messages: list[dict[str, str]]) -> LLMReply:
        raise RuntimeError("falha simulada do provedor")


@pytest.mark.parametrize(
    "scenario",
    ["early_refusal", "threshold_refusal", "answer", "model_error"],
)
def test_log_to_db_false_never_writes_ask_logs(base: Engine, scenario: str) -> None:
    kwargs: dict[str, Any] = {"log_to_db": False}
    question = "Qual foi a receita operacional líquida da WEG no 3T26?"
    if scenario == "early_refusal":
        question = "Qual o EBITDA do Itaú no 3T26?"
    elif scenario == "threshold_refusal":
        kwargs["embedder"] = FakeEmbedder(mixed(0.5, 0, 2))
    elif scenario == "answer":
        kwargs["llm"] = FakeLLM(ANSWER)
    else:
        kwargs["llm"] = FailingLLM()

    if scenario == "model_error":
        with pytest.raises(RuntimeError):
            _run(base, question, **kwargs)
    else:
        outcome = _run(base, question, **kwargs)
        assert outcome is not None
    assert _logs(base) == []


def test_threshold_refusal_keeps_hits_with_similarity(base: Engine) -> None:
    outcome = _run(
        base,
        "Qual foi a receita operacional líquida da WEG no 3T26?",
        embedder=FakeEmbedder(mixed(0.5, 0, 2)),
        log_to_db=False,
    )
    assert outcome.refused and outcome.refusal_reason == "no_relevant_context"
    assert outcome.hits, "a recusa por limiar precisa devolver os trechos com similaridade"
    assert all(hit.similarity < 0.68 for hit in outcome.hits)


def test_early_refusal_has_no_hits(base: Engine) -> None:
    outcome = _run(base, "Qual o EBITDA do Itaú no 3T26?", log_to_db=False)
    assert outcome.refusal_reason == "company_not_in_base"
    assert outcome.hits == []


def test_default_still_writes_ask_log(base: Engine) -> None:
    _run(base, "Qual foi a receita operacional líquida da WEG no 3T26?", llm=FakeLLM(ANSWER))
    assert len(_logs(base)) == 1


def test_api_returns_the_unit_of_the_cited_table(engine: Engine) -> None:
    from ridar.api.main import create_app

    with Session(engine) as session, session.begin():
        doc = _document(session, 3, "a")
        session.add(
            _chunk(
                doc,
                0,
                "Seção: Resultado\n"
                "Tabela 2 da página 1: Receita\n"
                "Unidade: R$ milhões (declarada na tabela)\n"
                "Colunas: Rótulo | 3T26\n"
                "Receita Líquida | 3T26: 10.860.809",
                unit(0),
            )
        )
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: engine
    app.dependency_overrides[get_embedder] = lambda: FakeEmbedder(unit(0))
    app.dependency_overrides[get_llm] = lambda: FakeLLM(
        '{"answer": "A receita líquida foi R$ 10.860.809 milhões [1].", "refused": false, '
        '"reason": null, "cited": [1]}'
    )

    response = TestClient(app).post(
        "/ask", json={"question": "Qual a receita?", "ticker": "WEGE3", "quarter": "3Q26"}
    )

    assert response.status_code == 200
    (citation,) = response.json()["citations"]
    assert citation["unit"] == "R$ milhões"
    assert "Unidade:" not in citation["excerpt"]
    assert "10.860.809" in citation["excerpt"]
