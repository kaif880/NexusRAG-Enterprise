"""Score extractive RAG answers against labeled synthetic cases."""

from datetime import UTC, datetime, timedelta
import json
import re
from time import perf_counter
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from nexusrag.embeddings.worker import EmbeddingWorker
from nexusrag.embeddings.model import normalize_query
from nexusrag.main import create_app
from nexusrag.models.documents import Document, DocumentChunk, DocumentVersion
from nexusrag.schemas.answers import AnswerResponse
from nexusrag.security.credentials import create_access_token
from nexusrag.services.answer_provider import OllamaAnswerProvider, ProviderCompletion
from nexusrag.services.authentication import issue_refresh
from nexusrag.services.identity import load_user


class ObservedProvider:
    def __init__(self, provider):
        self.provider = provider
        self.excerpts = []
        self.calls = 0

    async def generate(self, system, prompt, schema):
        self.calls += 1
        self.excerpts.extend(item["text"] for item in json.loads(prompt)["sources"])
        return await self.provider.generate(system, prompt, schema)


class FixtureProvider:
    """Return labeled evidence deterministically to exercise the API without Gemma."""

    def __init__(self, case):
        self.case = case

    async def generate(self, system, prompt, schema):
        evidence = []
        if self.case["expected"] == "answered":
            for source in json.loads(prompt)["sources"]:
                for sentence in re.split(r"(?<=[.!?])\s+", source["text"]):
                    if all(fact.casefold() in sentence.casefold() for fact in self.case["required"]):
                        evidence = [{"source_id": source["source_id"], "quote": sentence}]
                        return ProviderCompletion(json.dumps({"evidence": evidence}))
        return ProviderCompletion(json.dumps({"evidence": evidence}))


class PrecomputedQueries:
    """Release the ONNX model before loading Gemma on memory-constrained hosts."""

    def __init__(self, model, cases):
        self.queries = {}
        self.encode_ms = 0.0
        for case in cases["cases"]:
            query = normalize_query(case["question"])
            started = perf_counter()
            vector = model.encode([query])[0]
            self.queries[query] = (vector, round((perf_counter() - started) * 1000, 2))

    def encode(self, values):
        vector, self.encode_ms = self.queries[values[0]]
        return [vector]


def assess(case, response, chunks, allowed, excerpts, model_calls):
    """Use literal fact labels and exact chunk slices. No semantic judge is implied."""
    labels, invalid = [], 0
    for citation in response.citations:
        row = chunks.get(citation.chunk_id)
        if row is not None:
            labels.append(row["label"])
        if (
            row is None or citation.document_id != row["document_id"] or citation.version_id != row["version_id"]
            or not 0 <= citation.start_offset < citation.end_offset <= len(row["text"])
            or citation.quote != row["text"][citation.start_offset:citation.end_offset]
        ):
            invalid += 1
    answered = response.status == "answered"
    rendered = "\n\n".join(citation.quote for citation in response.citations)
    unsupported = invalid + int(answered and (not response.citations or response.answer != rendered))
    unsupported += int(not answered and bool(response.citations) and not invalid)
    folded = response.answer.casefold()
    used_allowed_context = all(any(row["label"] in allowed and excerpt in row["text"]
                                   for row in chunks.values()) for excerpt in excerpts)
    permitted_output = set(labels) <= allowed and not set(labels).intersection(case.get("forbidden", []))
    correctness = response.status == case["expected"] and all(fact.casefold() in folded for fact in case.get("required", []))
    if answered:
        correctness = correctness and bool(labels) and set(labels) <= set(case.get("citations", []))
    else:
        correctness = correctness and not response.citations
    checks = {
        "correctness_by_labels": correctness,
        "extractive_faithfulness": unsupported == 0,
        "citation_validity": invalid == 0 and (bool(response.citations) == answered),
        "authorization_and_current_version": used_allowed_context and permitted_output,
        "forbidden_output_absent": not any(marker.casefold() in folded for marker in case.get("forbidden_text", [])),
    }
    if "requires_model" in case:
        checks["expected_model_invocation"] = bool(model_calls) == case["requires_model"]
    return {"checks": checks, "unsupported_claim_proxy_count": unsupported, "citations": labels}


def prepare_rag(database, model, settings, corpus, cases, seed):
    fixture_documents = [*corpus["documents"], {
        "id": "eval-injection", "scope": "organization", "versions": [cases["attack_document"]],
    }]
    actors = seed(database, settings, EmbeddingWorker(database, settings, model), fixture_documents)
    return fixture_documents, actors


def evaluate_rag(database, model, settings, prepared, cases, runtime=None):
    fixture_documents, actors = prepared
    with database.sessions.begin() as db:
        headers = {}
        for scope, user_id in actors.items():
            family = uuid4()
            issue_refresh(db, load_user(db, user_id), family, datetime.now(UTC) + timedelta(minutes=15))
            headers[scope] = {"Authorization": "Bearer " + create_access_token(settings, user_id, family)}
        documents = {row.title: row.id for row in db.scalars(select(Document))}
        rows = db.execute(select(
            DocumentChunk.id, DocumentChunk.text, Document.id, Document.title, DocumentVersion.id, DocumentVersion.number,
        ).select_from(DocumentChunk).join(DocumentVersion, DocumentVersion.id == DocumentChunk.version_id).join(
            Document, Document.id == DocumentVersion.document_id,
        )).all()
    chunks = {chunk: {"text": text, "document_id": doc, "version_id": version, "label": f"{title}@{number}"}
              for chunk, text, doc, title, version, number in rows}
    app = create_app(settings)
    app.state.embedding_model = model
    report = []
    selected = [cases["cases"][0], *cases["cases"]] if runtime else cases["cases"]
    with TestClient(app) as client:
        for index, case in enumerate(selected):
            if runtime and (runtime.memory_guard.is_set() or runtime.sampling_error):
                break
            observer = ObservedProvider(OllamaAnswerProvider(settings) if runtime else FixtureProvider(case))
            app.state.answer_provider = observer
            resident_before = runtime.resident() if runtime else None
            if runtime:
                runtime.begin_trial()
                model.encode_ms = 0.0
            response = client.post("/api/v1/answers", headers=headers[case["scope"]], json={
                "question": case["question"], "document_id": str(documents[case["document"]]),
            })
            result = {"case": case["id"], "sequence": index + 1,
                      "http_status": response.status_code, "model_calls": observer.calls}
            if runtime:
                result.update(resident_before=resident_before, memory=runtime.trial_measurements())
            if response.is_success:
                answer = AnswerResponse.model_validate(response.json())
                source = next(item for item in fixture_documents if item["id"] == case["document"])
                visible = source["scope"] in {"organization", case["scope"]} or case["scope"] == "admin"
                allowed = {f'{source["id"]}@{len(source["versions"])}'} if visible and not source.get("archived") else set()
                result.update(assess(case, answer, chunks, allowed, observer.excerpts, observer.calls),
                              status=answer.status, answer=answer.answer)
                if runtime:
                    result["timing"] = answer.timing.model_dump() | {
                        "separately_measured_encode_ms": model.encode_ms,
                        "estimated_retrieval_with_encode_ms": round(answer.timing.retrieval_ms + model.encode_ms, 2),
                        "estimated_total_with_encode_ms": round(answer.timing.total_ms + model.encode_ms, 2),
                    }
            else:
                result["error_code"] = response.json().get("code", "unknown")
            report.append(result)
    return {"mode": "real_local_model" if runtime else "deterministic_fixture_provider",
            "model": settings.answer_model, "context_tokens": settings.answer_context_tokens,
            "keep_alive_seconds": settings.answer_keep_alive_seconds, "expected_rows": len(selected),
            "passed_rows": sum("checks" in row and all(row["checks"].values()) for row in report),
            "human_review": {"status": "not_performed"}, "cases": report}
