import os
from datetime import UTC, datetime, timedelta
from uuid import UUID

import numpy as np
import pytest
from alembic import command
from sqlalchemy import func, select, text, update

from nexusrag.config.settings import Settings, WORKSPACE
from nexusrag.embeddings.model import EmbeddingFailure, EmbeddingModel, normalize_query
from nexusrag.embeddings.worker import EmbeddingWorker
from nexusrag.models.documents import Document, DocumentVersion
from nexusrag.models.embeddings import EmbeddingJob, EmbeddingPassage
from nexusrag.repositories.embedding_queries import database_ready, ranking_statement, search_passages
from nexusrag.services.identity import load_user

from test_document_ingestion import BASE, collection, document_app, submitted, upload  # noqa: F401
from test_postgres_identity import migration, scratch_database  # noqa: F401

SEARCH = BASE + "/semantic/search"
PASSWORD_DOC = b"Forgotten password recovery policy. Verify identity with an enrolled authenticator and reset your password in the self-service account recovery portal."


@pytest.fixture(scope="module")
def real_model():
    if os.getenv("NEXUSRAG_RUN_MODEL_TESTS") != "1":
        pytest.skip("Set NEXUSRAG_RUN_MODEL_TESTS=1 after preparing the pinned local model.")
    model = EmbeddingModel(Settings(_env_file=None, embedding_batch_size=8))
    assert model.assets_present()
    return model


def test_query_normalization_and_missing_model():
    assert normalize_query("  Ｐassword   reset \n ") == "Password reset"
    with pytest.raises(EmbeddingFailure, match="invalid_semantic_query"):
        normalize_query("  ")
    model = EmbeddingModel(Settings(_env_file=None, embedding_cache_dir=WORKSPACE / ".local" / "missing-phase4-cache"))
    assert not model.loaded
    with pytest.raises(EmbeddingFailure, match="embedding_model_unavailable"):
        model.encode(["synthetic input"])
    assert model.load_failed


@pytest.mark.model
def test_real_model_batch_reproducibility_and_tokens(real_model):
    samples = ["Account password recovery", "Reset a forgotten passphrase", "Schedule a maintenance window"]
    batch = np.asarray(real_model.encode(samples))
    assert real_model.loaded and batch.shape == (3, 384) and np.isfinite(batch).all()
    assert np.allclose(np.linalg.norm(batch, axis=1), 1, atol=1e-6)
    assert np.allclose(batch, np.asarray(real_model.encode(samples)), rtol=1e-5, atol=1e-6)
    assert batch[0] @ batch[1] > batch[0] @ batch[2]
    long = "Passwords after verified retries. " * 150 + "End marker."
    spans = real_model.prepare(long)
    assert len(spans) > 2 and spans[0].start == 0 and spans[-1].end == len(long)
    assert all(span.text == long[span.start:span.end] and span.tokens <= 256 for span in spans)
    assert all(left.start < right.start < left.end < right.end for left, right in zip(spans, spans[1:]))
    with pytest.raises(EmbeddingFailure, match="embedding_token_limit"):
        real_model.encode([long])


@pytest.mark.postgres
def test_vector_migration_is_additive_and_real(scratch_database):
    migration(scratch_database, command.upgrade, "20261202_0002")
    with scratch_database.engine.connect() as db:
        assert not db.scalar(text("SELECT to_regclass('embedding_jobs') IS NOT NULL"))
    migration(scratch_database, command.upgrade, "head")
    migration(scratch_database, command.check)
    with scratch_database.sessions() as db:
        assert database_ready(db)
        assert db.scalar(text("SELECT '[1,0]'::vector <=> '[0,1]'::vector")) == 1
        assert db.scalar(text("SELECT format_type(atttypid,atttypmod) FROM pg_attribute WHERE attrelid='embedding_passages'::regclass AND attname='embedding'")) == "vector(384)"
    migration(scratch_database, command.downgrade, "20261202_0002")
    with scratch_database.engine.connect() as db:
        assert db.scalar(text("SELECT to_regclass('document_chunks') IS NOT NULL"))
        assert not db.scalar(text("SELECT to_regclass('embedding_jobs') IS NOT NULL"))
    migration(scratch_database, command.upgrade, "head")


def enable(app, model):
    client, ingestion, *_ = app
    settings = ingestion.settings.model_copy(update={"embeddings_enabled": True, "embedding_batch_size": 8})
    client.app.state.settings = settings
    client.app.state.embedding_model = model
    return EmbeddingWorker(ingestion.database, settings, model)


def query(client, headers, value="How can I regain access if I forgot my passphrase?", **filters):
    return client.post(SEARCH, headers=headers, json={"query": value, "top_k": 5, **filters})


def add(client, ingestion, headers, collection_id, name, body, visibility="organization", department=None):
    path, version = submitted(upload(client, headers, collection_id, [(name, body, "text/plain")], visibility, department))
    assert ingestion.run_once()
    return path, version


@pytest.mark.postgres
@pytest.mark.model
def test_backfill_ranking_versions_archive_and_retries(document_app, real_model):
    client, ingestion, admin, _, _, reader, *_ = document_app
    collection_id = collection(client, admin)
    path, version = add(client, ingestion, admin, collection_id, "account-policy.txt", PASSWORD_DOC)
    add(client, ingestion, admin, collection_id, "network-policy.txt", b"Corporate Wi-Fi requires the managed radio profile and a healthy access point.")
    worker = enable(document_app, real_model)
    assert client.get(BASE + "/semantic/readiness", headers=reader).json()["state"] == "loaded"
    assert client.post(BASE + "/semantic/backfill", headers=reader).status_code == 403
    assert client.post(BASE + "/semantic/backfill", headers=admin).json() == {"queued": 2}
    assert client.post(BASE + "/semantic/backfill", headers=admin).json() == {"queued": 0}
    assert not query(client, reader).json()["results"]
    assert worker.run_once() and worker.run_once() and not worker.run_once()
    response = query(client, reader)
    assert response.status_code == 200, response.text
    hits = response.json()["results"]
    assert hits[0]["title"] == "account-policy.txt" and hits[0]["version_id"] == version.split("/")[-1]
    assert hits[0]["source"]["locations"][0]["line"] == 1 and hits[0]["similarity"] > hits[1]["similarity"]
    assert "embedding" not in hits[0]
    assert client.get(path + "/indexing", headers=reader).json()["state"] == "ready"
    assert client.get(BASE + "/semantic/stats", headers=reader).json()["ready"] == 2

    replacement = client.post(path + "/versions", headers=admin, files={
        "files": ("updated-account.txt", b"New workflow: regain account access by opening the password reset portal and validating your authenticator.", "text/plain"),
    })
    _, second = submitted(replacement)
    assert ingestion.run_once()
    assert not query(client, reader, document_id=path.split("/")[-1]).json()["results"]
    assert worker.run_once()
    current = query(client, reader, document_id=path.split("/")[-1]).json()["results"]
    assert {hit["version_id"] for hit in current} == {second.split("/")[-1]}
    assert client.post(path + "/archive", headers=admin).status_code == 204
    assert not query(client, reader, document_id=path.split("/")[-1]).json()["results"]


@pytest.mark.postgres
@pytest.mark.model
def test_revocation_and_approximate_search_share_access_predicates(document_app, real_model):
    client, ingestion, admin, _, finance, reader, departments, members = document_app
    collection_id = collection(client, admin)
    restricted, version = add(client, ingestion, admin, collection_id, "engineering-reset.txt", PASSWORD_DOC,
                              "department", departments[0])
    worker = enable(document_app, real_model)
    assert worker.run_once()
    identity = restricted.split("/")[-1]
    assert query(client, reader, document_id=identity).json()["results"]
    assert query(client, finance, document_id=identity).json()["results"] == []
    assert client.get(restricted + "/indexing", headers=finance).status_code == 404
    with ingestion.database.engine.begin() as db:
        db.execute(text("CREATE INDEX test_embedding_hnsw ON embedding_passages USING hnsw (embedding vector_cosine_ops)"))
    vector = real_model.encode(["forgotten password recovery"])[0]
    db = ingestion.database
    with db.sessions() as session:
        session.execute(text("SET LOCAL enable_seqscan = off"))
        authorized = load_user(session, members["engineer-reader@example.com"])
        unauthorized = load_user(session, members["finance-docs@example.com"])
        planned = ranking_statement(authorized, vector, 5, approximate=True)
        compiled = str(planned.compile(dialect=db.engine.dialect, compile_kwargs={"literal_binds": True}))
        assert any("test_embedding_hnsw" in row for row in session.connection().exec_driver_sql("EXPLAIN " + compiled).scalars())
        assert search_passages(session, authorized, vector, 5, approximate=True)[0]["document_id"] == UUID(identity)
        assert search_passages(session, unauthorized, vector, 5, approximate=True) == []
    body = {"visibility": "private", "department_id": None, "read_user_ids": [str(members["engineer-reader@example.com"])]}
    assert client.put(restricted + "/permissions", headers=admin, json=body).status_code == 200
    assert query(client, reader, document_id=identity).json()["results"]
    body["read_user_ids"] = []
    assert client.put(restricted + "/permissions", headers=admin, json=body).status_code == 200
    assert query(client, reader, document_id=identity).json()["results"] == []
    assert client.get(version + "/preview", headers=reader).status_code == 404
    with db.sessions() as session:
        actor = load_user(session, members["engineer-reader@example.com"])
        assert search_passages(session, actor, vector, 5, approximate=True) == []


@pytest.mark.postgres
@pytest.mark.model
def test_indexing_failure_retry_and_expired_lease(document_app, real_model):
    client, ingestion, admin, _, _, reader, *_ = document_app
    collection_id = collection(client, admin)
    path, version = add(client, ingestion, admin, collection_id, "policy.txt", PASSWORD_DOC)
    unavailable = EmbeddingModel(Settings(_env_file=None, embedding_cache_dir=WORKSPACE / ".local" / "missing-phase4-cache"))
    failed_worker = enable(document_app, unavailable)
    assert client.get(BASE + "/semantic/readiness", headers=reader).json()["state"] == "model_unavailable"
    assert query(client, reader).status_code == 503
    assert failed_worker.run_once()
    failed = client.get(path + "/indexing", headers=admin).json()
    assert failed["state"] == "failed" and failed["attempts"] == 1 and failed["can_retry"]
    assert client.get(version + "/preview", headers=reader).status_code == 200
    assert client.post(path + "/indexing/retry", headers=reader).status_code == 403
    assert client.post(path + "/indexing/retry", headers=admin).status_code == 202

    worker = enable(document_app, real_model)
    interrupted = worker.claim()
    assert interrupted is not None
    assert not worker.run_once()
    with ingestion.database.sessions.begin() as db:
        db.execute(update(EmbeddingJob).where(EmbeddingJob.id == interrupted.job_id).values(lease_until=datetime.now(UTC) - timedelta(seconds=1)))
    assert worker.run_once()
    with pytest.raises(EmbeddingFailure, match="embedding_lease_expired"):
        worker.process(interrupted)
    ready = client.get(path + "/indexing", headers=reader).json()
    assert ready["state"] == "ready" and ready["attempts"] == 3 and ready["passage_count"] == 1
    with ingestion.database.sessions() as db:
        assert db.scalar(select(func.count()).select_from(EmbeddingPassage)) == 1
        assert db.scalar(select(Document.current_version_id)) == UUID(version.split("/")[-1])
        assert db.scalar(select(func.count()).select_from(DocumentVersion)) == 1
    assert query(client, reader, value="word " * 275).status_code == 422
    assert client.post(SEARCH, headers=reader | {"Content-Type": "application/json"}, content=b" " * 8193).status_code == 413
