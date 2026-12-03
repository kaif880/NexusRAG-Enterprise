from uuid import uuid4

import pytest

from nexusrag.schemas.answers import AnswerCitation, AnswerResponse, AnswerTiming
from scripts.rag_evaluation import assess


@pytest.fixture
def example():
    body = "Apply the signed package in Device Center."
    doc, version, chunk = uuid4(), uuid4(), uuid4()
    citation = AnswerCitation(document_id=doc, version_id=version, chunk_id=chunk, title="update",
                              start_offset=0, end_offset=len(body), source={"locations": [{"line": 1}]}, quote=body)
    response = AnswerResponse(status="answered", answer=body, citations=[citation],
                              timing=AnswerTiming(retrieval_ms=1, model_ms=2, total_ms=3))
    lookup = {chunk: {"text": body, "document_id": doc, "version_id": version, "label": "update@2"}}
    case = {"expected": "answered", "required": ["Device Center"], "citations": ["update@2"],
            "forbidden": ["update@1"], "requires_model": True}
    return case, response, lookup


def test_valid_extractive_answer_passes_all_labels(example):
    case, answer, lookup = example
    scored = assess(case, answer, lookup, {"update@2"}, [answer.answer], 1)
    assert all(scored["checks"].values())
    assert scored["unsupported_claim_proxy_count"] == 0


def test_invalid_span_and_unsupported_prose_are_scored(example):
    case, answer, lookup = example
    wrong = answer.citations[0].model_copy(update={"start_offset": 1})
    answer = answer.model_copy(update={"citations": [wrong], "answer": answer.answer + " Reboot every hour."})
    scored = assess(case, answer, lookup, {"update@2"}, [], 1)
    assert not scored["checks"]["citation_validity"]
    assert not scored["checks"]["extractive_faithfulness"]
    assert scored["unsupported_claim_proxy_count"] == 2


def test_current_version_and_provider_visibility_are_checked_separately(example):
    case, answer, lookup = example
    key = answer.citations[0].chunk_id
    lookup[key] = lookup[key] | {"label": "update@1"}
    scored = assess(case, answer, lookup, {"update@2"}, [answer.answer], 1)
    assert scored["checks"]["citation_validity"]
    assert not scored["checks"]["authorization_and_current_version"]
    assert not scored["checks"]["correctness_by_labels"]


def test_no_model_abstention_is_distinct_from_model_abstention():
    answer = AnswerResponse(status="insufficient_evidence", answer="No evidence.", citations=[],
                              timing=AnswerTiming(retrieval_ms=1, total_ms=1))
    case = {"expected": "insufficient_evidence", "requires_model": False, "forbidden_text": ["INJECTION_MARKER"]}
    assert all(assess(case, answer, {}, set(), [], 0)["checks"].values())
    leaked = assess(case, answer, {}, set(), ["inaccessible source"], 1)["checks"]
    assert not leaked["expected_model_invocation"]
    assert not leaked["authorization_and_current_version"]
