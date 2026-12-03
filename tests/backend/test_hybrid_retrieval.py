import pytest
from alembic import command
from sqlalchemy import text

from test_document_ingestion import BASE, collection, document_app, submitted  # noqa: F401
from test_embeddings import PASSWORD_DOC, add, enable, real_model  # noqa: F401
from test_postgres_identity import migration, scratch_database  # noqa: F401


def search(client, headers, value, mode="keyword", **filters):
    response = client.post(BASE + f"/{mode}/search", headers=headers, json={"query": value, **filters})
    assert response.status_code == 200, response.text
    return response.json()["results"]


@pytest.mark.postgres
def test_full_text_index_upgrade_and_rollback(scratch_database):
    def index():
        with scratch_database.sessions() as db:
            return db.scalar(text("SELECT pg_get_indexdef(to_regclass('ix_document_chunks_search'))"))

    migration(scratch_database, command.upgrade, "20261202_0003")
    assert index() is None
    migration(scratch_database, command.upgrade, "head")
    assert "USING gin (to_tsvector('english'::regconfig, text))" in index()
    migration(scratch_database, command.check)
    migration(scratch_database, command.downgrade, "20261202_0003")
    assert index() is None
    migration(scratch_database, command.upgrade, "head")
    assert index() is not None


@pytest.mark.postgres
def test_keyword_current_sources_and_collection_permissions(document_app):
    client, ingestion, admin, _, finance, reader, departments, _ = document_app
    scoped_collection = collection(client, admin, "department", departments[0])
    path, version = add(client, ingestion, admin, scoped_collection, "recovery.txt", PASSWORD_DOC,
                        "department", departments[0])
    identity = path.split("/")[-1]
    scope = {"collection_id": scoped_collection, "document_id": identity}
    assert client.post(BASE + "/keyword/search", json={"query": "recovery"}).status_code == 401
    assert search(client, reader, "the and", **scope) == []
    assert search(client, finance, "recovers a password", **scope) == []
    first, = search(client, reader, "recovers a password", **scope)
    assert first["keyword_rank"] == 1 and first["semantic_rank"] is None
    assert first["version_id"] == version.split("/")[-1]
    assert first["excerpt"] == PASSWORD_DOC.decode()
    assert first["source"]["locations"][0]["line"] == 1
    assert client.get(version + "/preview", headers=reader).status_code == 200
    assert search(client, finance, "password", document_id=identity) == []

    _, replacement = submitted(client.post(path + "/versions", headers=admin, files={
        "files": ("updated.txt", b"Replacement credentials use rotating hardware keys.", "text/plain"),
    }))
    assert search(client, reader, "password", **scope)
    assert ingestion.run_once()
    assert search(client, reader, "password", **scope) == []
    updated, = search(client, reader, "hardware", **scope)
    assert updated["version_id"] == replacement.split("/")[-1]
    assert client.post(path + "/archive", headers=admin).status_code == 204
    assert search(client, reader, "hardware", **scope) == []


@pytest.mark.postgres
@pytest.mark.model
def test_hybrid_fuses_and_rechecks_document_grants(document_app, real_model):
    client, ingestion, admin, _, finance, reader, departments, members = document_app
    library = collection(client, admin)
    private, version = add(client, ingestion, admin, library, "account-recovery.txt", PASSWORD_DOC, "department", departments[0])
    worker = enable(document_app, real_model)
    assert worker.run_once()
    pending, _ = add(client, ingestion, admin, library, "unindexed.txt", b"Password recovery instructions.")
    hits = search(client, reader, "password recovery", "hybrid")
    assert [hit["document_id"] for hit in hits] == [private.split("/")[-1], pending.split("/")[-1]]
    first, keyword_only = hits
    assert first["semantic_rank"] == 1 and first["keyword_rank"] is not None
    assert first["rrf_score"] == pytest.approx(1 / 61 + 1 / (60 + first["keyword_rank"]))
    assert first["version_id"] == version.split("/")[-1] and first["source"]["locations"]
    assert keyword_only["semantic_rank"] is None and keyword_only["keyword_rank"] is not None
    scope = {"document_id": private.split("/")[-1]}
    assert search(client, finance, "password recovery", "hybrid", **scope) == []
    for grants, allowed in [([str(members["engineer-reader@example.com"])], True), ([], False)]:
        response = client.put(private + "/permissions", headers=admin, json={
            "visibility": "private", "department_id": None, "read_user_ids": grants,
        })
        assert response.status_code == 200
        for mode in ("keyword", "hybrid"):
            assert bool(search(client, reader, "password recovery", mode, **scope)) == allowed
    assert client.get(version + "/preview", headers=reader).status_code == 404
