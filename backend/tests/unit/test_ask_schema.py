from ridar.api.schemas import AskResponse, RetrievalOut


def test_retrieval_is_optional_for_early_refusals() -> None:
    body = AskResponse.model_validate(
        {
            "answer": None,
            "refused": True,
            "refusal_reason": "company_not_in_base",
            "citations": [],
            "usage": {
                "input_tokens": 0,
                "output_tokens": 0,
                "cache_hit_tokens": 0,
                "latency_ms": {"embed": 0, "search": 0, "llm": 0, "total": 1},
            },
        }
    )

    assert body.retrieval is None


def test_retrieval_keeps_measured_similarity_and_limits() -> None:
    retrieval = RetrievalOut(top_k=8, retrieved=5, top_similarity=0.61, min_similarity=0.68)

    assert retrieval.model_dump() == {
        "top_k": 8,
        "retrieved": 5,
        "top_similarity": 0.61,
        "min_similarity": 0.68,
    }
