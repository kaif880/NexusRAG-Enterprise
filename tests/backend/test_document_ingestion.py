import io
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from alembic import command
from fastapi.testclient import TestClient
from psycopg import sql
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject
from sqlalchemy import inspect, select

from nexusrag.cli import initialize_admin
from nexusrag.config.settings import WORKSPACE, Settings
from nexusrag.ingestion.chunking import partition
from nexusrag.ingestion.parsers import DOCX_TYPE, WORD, Block, ParseFailure, extract
from nexusrag.ingestion.worker import Worker
from nexusrag.main import create_app
from nexusrag.models.documents import DocumentChunk, DocumentVersion, IngestionJob
from nexusrag.models.identity import AuditEvent, Department
from nexusrag.repositories.mcp_database import provision_worker, unenroll_worker
from nexusrag.schemas.identity import UserCreate
from nexusrag.security.permissions import RoleCode
from nexusrag.services.identity import create_user
from test_postgres_identity import AUTH, ORIGIN, bearer, login, migration, scratch_database  # noqa: F401

BASE = "/api/v1"


def pdf_fixture(*, scanned=False, encrypted=False):
    writer = PdfWriter()
    page = writer.add_blank_page(width=256, height=128)
    if scanned:
        image = DecodedStreamObject()
        image.update({
            NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(1), NameObject("/Height"): NumberObject(1),
            NameObject("/ColorSpace"): NameObject("/DeviceGray"), NameObject("/BitsPerComponent"): NumberObject(8),
        })
        image.set_data(b"\x7f")
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): writer._add_object(image)})
        })
        data = b"q 100 0 0 100 5 5 cm /Im0 Do Q"
    else:
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({
                NameObject("/F1"): DictionaryObject({
                    NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                    NameObject("/BaseFont"): NameObject("/Helvetica"),
                })
            })
        })
        data = b"BT /F1 12 Tf 10 60 Td (Quartz brief) Tj ET"
    contents = DecodedStreamObject()
    contents.set_data(data)
    page[NameObject("/Contents")] = writer._add_object(contents)
    if encrypted:
        writer.encrypt(token_urlsafe(16))
    stream = io.BytesIO()
    writer.write(stream)
    return stream.getvalue()


def docx_fixture(*, unsafe=False, expanded=False):
    stream = io.BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", f'<Types><Override PartName="/word/document.xml" ContentType="{DOCX_TYPE}"/></Types>')
        archive.writestr("word/document.xml", f'''<w:document xmlns:w="{WORD[1:-1]}"><w:body>
            <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Team charter</w:t></w:r></w:p>
            <w:p><w:r><w:t>Keep café notes current.</w:t></w:r></w:p></w:body></w:document>''')
        if unsafe:
            archive.writestr("../outside.txt", "synthetic")
        if expanded:
            archive.writestr("word/extra.xml", "x" * 120_000)
    return stream.getvalue()


@pytest.mark.parametrize(("extension", "content", "expected", "locator"), [
    ("txt", "Résumé first\n\nSecond paragraph".encode("utf-16"), "Résumé first", {"line": 1, "paragraph": 1}),
    ("md", "# Incident guide\n\nRotate the café keys.".encode(), "Rotate the café keys.", {"heading": "Incident guide", "paragraph": 1}),
    ("csv", 'team,status\n"Lab, A",ready\n'.encode(), "Lab, A | ready", {"row": 2, "line": 2}),
    ("docx", docx_fixture(), "Keep café notes current.", {"paragraph": 2, "heading": "Team charter"}),
    ("pdf", pdf_fixture(), "Quartz brief", {"page": 1, "paragraph": 1}),
])
def test_format_text_and_sources(tmp_path, extension, content, expected, locator):
    path = tmp_path / "sample"
    path.write_bytes(content)
    blocks = list(extract(path, extension))
    matching = [block for block in blocks if expected in block.text]
    assert matching and all(matching[0].source[key] == value for key, value in locator.items())


@pytest.mark.parametrize(("extension", "content", "code"), [
    ("txt", b"\n\n", "empty_document"), ("csv", b"a,b\none\n", "malformed_csv"),
    ("csv", b'a,b\n"unclosed', "malformed_csv"),
    ("pdf", pdf_fixture(scanned=True), "ocr_required"),
    ("pdf", pdf_fixture(encrypted=True), "encrypted_pdf"),
    ("docx", docx_fixture(unsafe=True), "unsafe_archive"),
    ("docx", docx_fixture(expanded=True), "archive_limit"),
])
def test_user_facing_parse_failures(tmp_path, extension, content, code):
    path = tmp_path / "sample"
    path.write_bytes(content)
    with pytest.raises(ParseFailure, match=code):
        list(partition(extract(path, extension), 200, 40))


def test_chunk_size_overlap_order_and_locations():
    blocks = [
        Block("x" * 370, {"page": 1, "paragraph": 1}),
        Block("second page", {"page": 2, "paragraph": 1}),
    ]
    chunks = list(partition(blocks, 200, 40))
    assert chunks == list(partition(blocks, 200, 40))
    assert [len(chunk.text) for chunk in chunks] == [200, 200, 50, 11]
    assert [chunk.source["start"] for chunk in chunks] == [0, 160, 320, 0]
    assert [chunk.source["locations"][0]["page"] for chunk in chunks] == [1, 1, 1, 2]


@pytest.fixture
def document_app(scratch_database):
    migration(scratch_database, command.upgrade, "head")
    password = token_urlsafe(24)
    with scratch_database.sessions() as db:
        one = Department(name="Engineering")
        two = Department(name="Finance")
        db.add_all([one, two])
        db.flush()
        initialize_admin(db, UserCreate(email="admin-docs@example.com", display_name="Test Admin", password=password))
        members = {}
        for email, department, role in (
            ("engineer-docs@example.com", one, RoleCode.IT_ENGINEER),
            ("finance-docs@example.com", two, RoleCode.EMPLOYEE),
            ("engineer-reader@example.com", one, RoleCode.EMPLOYEE),
        ):
            user = create_user(db, UserCreate(email=email, display_name="Test Member", password=password, department_id=department.id), role)
            members[email] = user.id
        db.commit()
        departments = one.id, two.id
    username, worker_password = f"nexusrag_mcp_test_{uuid4().hex}", token_urlsafe(28)
    with scratch_database.engine.begin() as db:
        provision_worker(db, username, worker_password)
    worker_url = scratch_database.engine.url.set(username=username, password=worker_password)
    try:
        local = WORKSPACE / ".local"
        local.mkdir(exist_ok=True)
        with TemporaryDirectory(prefix="documents-test-", dir=local) as directory:
            settings = Settings(
                _env_file=None, database_url=scratch_database.engine.url.render_as_string(hide_password=False),
                mcp_database_url=worker_url.render_as_string(hide_password=False),
                jwt_secret=token_urlsafe(48), cors_origins=[ORIGIN], environment="development",
                document_storage_dir=Path(directory), document_max_bytes=64 * 1024, document_batch_limit=5,
            )
            with TestClient(create_app(settings)) as client:
                admin = bearer(login(client, "admin-docs@example.com", password))
                engineer = bearer(login(client, "engineer-docs@example.com", password))
                finance = bearer(login(client, "finance-docs@example.com", password))
                reader = bearer(login(client, "engineer-reader@example.com", password))
                yield client, Worker(scratch_database, settings), admin, engineer, finance, reader, departments, members
    finally:
        with scratch_database.engine.begin() as db:
            unenroll_worker(db, username)
            raw = db.connection.driver_connection
            identifier = sql.Identifier(username)
            raw.execute(sql.SQL("DROP OWNED BY {}").format(identifier))
            raw.execute(sql.SQL("DROP ROLE {}").format(identifier))


def collection(client, headers, visibility="organization", department=None):
    response = client.post(BASE + "/collections", headers=headers, json={
        "name": "Test Collection", "visibility": visibility,
        "department_id": str(department) if department else None,
    })
    assert response.status_code == 201, response.text
    return response.json()["id"]


def upload(client, headers, collection_id, files, visibility="organization", department=None):
    params = {"collection_id": collection_id, "visibility": visibility}
    if department:
        params["department_id"] = str(department)
    return client.post(BASE + "/documents", headers=headers, params=params, files=[("files", file) for file in files])


def submitted(response):
    assert response.status_code == 202, response.text
    body = response.json()
    document, version = body["document_ids"][0], body["version_ids"][0]
    path = f"{BASE}/documents/{document}"
    return path, f"{path}/versions/{version}"


@pytest.mark.postgres
def test_all_formats_ingest_and_download(document_app):
    client, worker, admin, _, _, reader, *_ = document_app
    col = collection(client, admin)
    files = [
        ("sample.pdf", pdf_fixture(), "application/pdf"),
        ("sample.docx", docx_fixture(), "application/zip"),
        ("sample.txt", "Unicode résumé".encode(), "text/plain"),
        ("sample.csv", b"department,status\nIT,ready\n", "text/csv"),
        ("sample.md", b"# Metadata\n\nChunk references.", "text/markdown"),
    ]
    response = upload(client, admin, col, files)
    assert response.status_code == 202, response.text
    body = response.json()
    assert client.get(BASE + "/documents/stats", headers=reader).json()["processing"] == 5
    for _ in files:
        assert worker.run_once()
    assert not worker.run_once()
    assert client.get(BASE + "/documents/stats", headers=reader).json() == {
        "documents": 5, "ready": 5, "processing": 0, "failed": 0,
    }
    for document, version, file in zip(body["document_ids"], body["version_ids"], files, strict=True):
        endpoint = f"{BASE}/documents/{document}/versions/{version}"
        assert client.get(endpoint + "/status", headers=reader).json()["state"] == "ready"
        assert client.get(endpoint + "/chunks", headers=reader).json()["items"][0]["source"]["locations"]
        download = client.get(endpoint + "/download", headers=reader)
        assert download.status_code == 200 and download.content == file[1]
        assert download.headers["x-content-type-options"] == "nosniff"
        assert "attachment" in download.headers["content-disposition"]


@pytest.mark.postgres
def test_upload_bounds_duplicate_and_traversal(document_app):
    client, worker, admin, _, _, _, *_ = document_app
    col = collection(client, admin)
    assert upload(client, admin, col, [("bad.exe", b"data", "application/octet-stream")]).status_code == 415
    assert upload(client, admin, col, [("bad.pdf", b"not a pdf", "application/pdf")]).status_code == 415
    assert upload(client, admin, col, [("bad.txt", b"", "text/plain")]).status_code == 422
    assert upload(client, admin, col, [("large.txt", b"s" * 65537, "text/plain")]).status_code == 413
    assert upload(client, admin, col, [("file.txt", b"same", "text/plain")] * 6).status_code == 400
    duplicate = upload(client, admin, col, [("file.txt", b"same", "text/plain")] * 2)
    assert duplicate.status_code == 409
    assert not list(worker.storage.root.glob("*.blob"))
    assert client.get(BASE + "/documents", headers=admin).json()["total"] == 0
    document, path = submitted(upload(client, admin, col, [("../../notes.txt", b"approved", "text/plain")]))
    assert worker.run_once()
    assert client.get(document, headers=admin).json()["title"] == "notes.txt"
    assert len(list(worker.storage.root.glob("*.blob"))) == 1
    assert client.get(path + "/download", headers=admin).content == b"approved"
    assert upload(client, admin, col, [("same.txt", b"approved", "text/plain")]).status_code == 409


@pytest.mark.postgres
def test_versions_failed_replacement_retry_and_recovery(document_app):
    client, worker, admin, *_ = document_app
    col = collection(client, admin)
    document, first = submitted(upload(client, admin, col, [("live.txt", b"Existing text", "text/plain")]))
    assert worker.run_once()
    original = client.get(document, headers=admin).json()["current_version_id"]
    _, failed = submitted(client.post(document + "/versions", headers=admin, files=[
        ("files", ("broken.pdf", b"%PDF-1.7\nsynthetic damaged content", "application/pdf")),
    ]))
    assert worker.run_once()
    assert client.get(failed + "/status", headers=admin).json()["error_code"] == "corrupt_document"
    assert client.get(document, headers=admin).json()["current_version_id"] == original
    assert client.get(first + "/preview", headers=admin).json()["text"] == "Existing text"
    assert client.post(failed + "/retry", headers=admin).status_code == 202
    assert worker.run_once()
    assert client.get(failed + "/status", headers=admin).json()["attempts"] == 2

    _, third = submitted(client.post(document + "/versions", headers=admin, files=[
        ("files", ("replacement.md", b"# Revised\n\nReplacement content.", "text/markdown")),
    ]))
    interrupted = worker.claim()
    assert interrupted is not None
    with worker.database.sessions() as db:
        job = db.get(IngestionJob, interrupted.job_id)
        job.lease_until = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    recovered = worker.claim()
    assert recovered is not None and recovered.token != interrupted.token
    result = worker.parse(recovered)
    assert not worker.finish(interrupted, result)
    assert worker.finish(recovered, result)
    assert client.get(third + "/status", headers=admin).json()["attempts"] == 2
    history = client.get(document + "/versions", headers=admin).json()["items"]
    assert [item["number"] for item in history] == [3, 2, 1]
    assert client.get(document, headers=admin).json()["current_version_id"] == history[0]["id"]
    with worker.database.sessions() as db:
        assert db.scalar(select(DocumentChunk).where(DocumentChunk.version_id == recovered.version_id))
    assert client.post(document + "/archive", headers=admin).status_code == 204
    assert client.get(BASE + "/documents", headers=admin).json()["total"] == 0
    assert client.get(BASE + "/documents?archived=true", headers=admin).json()["total"] == 1


@pytest.mark.postgres
def test_document_permissions_filter_every_endpoint(document_app):
    client, worker, admin, engineer, finance, reader, (engineering, finance_dept), members = document_app
    col = collection(client, admin)
    assert upload(client, finance, col, [("blocked.txt", b"blocked", "text/plain")]).status_code == 403
    assert upload(client, engineer, col, [("blocked.txt", b"blocked", "text/plain")],
                  "department", finance_dept).status_code == 403
    document, version = submitted(upload(client, engineer, col, [("engineering.txt", b"Department only", "text/plain")],
                                         "department", engineering))
    assert worker.run_once()
    assert client.get(BASE + "/documents", headers=finance).json()["total"] == 0
    for path in [document, document + "/versions", version + "/preview", version + "/chunks", version + "/download"]:
        assert client.get(path, headers=finance).status_code == 404
    assert client.get(version + "/download", headers=reader).status_code == 200
    assert client.post(document + "/archive", headers=reader).status_code == 403
    assert client.get(version + "/chunks").status_code == 401

    target = str(members["finance-docs@example.com"])
    changed = client.put(document + "/permissions", headers=admin, json={
        "visibility": "private", "read_user_ids": [target],
    })
    assert changed.status_code == 200
    assert client.get(version + "/preview", headers=finance).json()["text"] == "Department only"
    assert client.get(version + "/chunks", headers=reader).status_code == 404
    with worker.database.sessions() as db:
        audited = set(db.scalars(select(AuditEvent.action)))
        assert {"document_permissions_changed", "document_access_denied", "ingestion_ready"} <= audited
        assert db.scalar(select(DocumentVersion.filename)) == "engineering.txt"


@pytest.mark.postgres
def test_phase3_migration_preserves_phase2(scratch_database):
    migration(scratch_database, command.upgrade, "20261202_0001")
    migration(scratch_database, command.upgrade, "head")
    migration(scratch_database, command.check)
    assert "document_chunks" in inspect(scratch_database.engine).get_table_names()
    migration(scratch_database, command.downgrade, "20261202_0001")
    assert "users" in inspect(scratch_database.engine).get_table_names()
    assert "documents" not in inspect(scratch_database.engine).get_table_names()
    migration(scratch_database, command.upgrade, "head")
