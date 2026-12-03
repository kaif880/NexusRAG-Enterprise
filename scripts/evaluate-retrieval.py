"""Evaluate real MiniLM and pgvector in a disposable local PostgreSQL database."""

import argparse
import hashlib
import json
import os
import statistics
import sys
from math import ceil
from pathlib import Path
from secrets import token_urlsafe
from time import perf_counter
from uuid import uuid4, uuid5

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from nexusrag.config.settings import Settings
from nexusrag.embeddings.model import EmbeddingModel, normalize_query
from nexusrag.embeddings.profile import MODEL_ID, MODEL_REVISION, PREPROCESSING_VERSION
from nexusrag.embeddings.worker import EmbeddingWorker
from nexusrag.ingestion.chunking import partition
from nexusrag.ingestion.parsers import Block
from nexusrag.models.documents import Document, DocumentChunk, DocumentCollection, DocumentVersion, IngestionJob
from nexusrag.models.identity import Department
from nexusrag.repositories.database import Database
from nexusrag.repositories.embedding_queries import ranking_statement, search_passages
from nexusrag.repositories.hybrid_queries import search_hybrid, search_keyword
from nexusrag.schemas.identity import UserCreate
from nexusrag.security.permissions import RoleCode
from nexusrag.services.identity import create_user, load_user

FIXTURE = ROOT / "tests" / "fixtures" / "retrieval_phase4.json"
INDEX = "ix_eval_cosine_hnsw"


def write_version(db, document, number, content, settings):
    version_id = uuid4()
    body = content.encode()
    db.add(DocumentVersion(id=version_id, document_id=document.id, number=number, filename=document.title + ".txt",
                           format="txt", checksum=hashlib.sha256(body).hexdigest(), size_bytes=len(body),
                           uploaded_by=document.owner_id, preview_text=content))
    db.flush()
    db.add(IngestionJob(version_id=version_id, state="ready", stage="complete", request_id=uuid4()))
    block = Block(content, {"line": 1, "paragraph": 1})
    for position, chunk in enumerate(partition([block], settings.document_chunk_size, settings.document_chunk_overlap)):
        db.add(DocumentChunk(id=uuid5(version_id, str(position)), version_id=version_id, position=position,
                             text=chunk.text, source=chunk.source))
    document.current_version_id = version_id
    return version_id


def index(worker):
    for _ in range(100):
        if not worker.run_once():
            return
    raise RuntimeError("Synthetic indexing did not settle.")


def seed(database, settings, worker, fixtures):
    with database.sessions.begin() as db:
        departments = {name: Department(name=name.title()) for name in ("engineering", "finance")}
        db.add_all(departments.values())
        db.flush()
        actors = {
            scope: create_user(db, UserCreate(email=f"{scope}@example.com", display_name=scope,
                                              password=token_urlsafe(24), department_id=department.id if department else None),
                               RoleCode.ADMIN if scope == "admin" else RoleCode.EMPLOYEE).id
            for scope, department in {"admin": None, **departments}.items()
        }
        collection = DocumentCollection(name="Evaluation IT library", owner_id=actors["admin"], visibility="organization")
        db.add(collection)
        db.flush()
        documents = {}
        for item in fixtures:
            scope = item["scope"]
            department = departments.get(scope)
            document = Document(title=item["id"], collection_id=collection.id, owner_id=actors["admin"],
                                visibility="department" if department else scope, department_id=department.id if department else None)
            db.add(document)
            db.flush()
            write_version(db, document, 1, item["versions"][0], settings)
            documents[item["id"]] = document.id
    index(worker)
    with database.sessions.begin() as db:
        for item in fixtures:
            document = db.get(Document, documents[item["id"]])
            for number, content in enumerate(item["versions"][1:], start=2):
                write_version(db, document, number, content, settings)
            if item.get("archived"):
                db.execute(text("UPDATE documents SET archived_at=now() WHERE id=:id"), {"id": document.id})
    index(worker)
    return actors


def latency(values):
    ordered = sorted(values)
    return {"median": round(statistics.median(ordered), 3), "p95": round(ordered[ceil(len(ordered) * 0.95) - 1], 3)}


def rankings(db, actors, prepared, mode):
    positive = []
    rows = []
    durations = []
    checked = set()
    for case, vector, encode_ms in prepared:
        actor = load_user(db, actors[case.get("scope", "engineering")])
        approximate = mode == "hnsw"
        if approximate:
            db.execute(text("SET LOCAL enable_seqscan = off"))
            db.execute(text("SET LOCAL enable_bitmapscan = off"))
            db.execute(text("SET LOCAL enable_sort = off"))
            db.execute(text("SET LOCAL hnsw.iterative_scan = 'strict_order'"))
            scope = case.get("scope", "engineering")
            if scope not in checked:
                query = ranking_statement(actor, vector, 5, approximate=True)
                rendered = str(query.compile(dialect=db.bind.dialect, compile_kwargs={"literal_binds": True}))
                plan = db.connection().exec_driver_sql("EXPLAIN " + rendered).scalars().all()
                if not any(INDEX in step for step in plan):
                    raise RuntimeError("The measured approximate query did not use its HNSW index.")
                checked.add(scope)
        start = perf_counter()
        if mode == "keyword":
            hits = search_keyword(db, actor, normalize_query(case["query"]), 5)
        elif mode == "hybrid":
            hits = search_hybrid(db, actor, normalize_query(case["query"]), vector, 5)
        else:
            hits = search_passages(db, actor, vector, 5, approximate=approximate)
        durations.append((perf_counter() - start) * 1000)
        found = [f'{row["title"]}@{row["version_number"]}' for row in hits]
        if set(found) & set(case.get("forbidden", [])):
            raise RuntimeError("A forbidden or inactive source was retrieved.")
        relevant = set(case["relevant"])
        if relevant:
            positive.append((relevant, found))
        rows.append({"category": case["category"], "query": case["query"], "ranked": found,
                     "best_similarity": round(1 - hits[0]["distance"], 4) if hits and "distance" in hits[0] else None,
                     "search_ms": round((0 if mode == "keyword" else encode_ms) + durations[-1], 3)})
    summary = {f"recall_at_{k}": round(statistics.mean(len(relevant & set(found[:k])) / len(relevant)
                                                   for relevant, found in positive), 4) for k in (1, 3, 5)}
    summary["mrr_at_5"] = round(statistics.mean(next((1 / rank for rank, label in enumerate(found, 1) if label in relevant), 0)
                                                for relevant, found in positive), 4)
    summary.update(sql_ms=latency(durations), search_ms=latency([row["search_ms"] for row in rows]),
                   positive_queries=len(positive), no_relevant_queries=len(rows) - len(positive),
                   verified_hnsw_scopes=sorted(checked))
    return summary, rows


def evaluate(database, model, configuration, *, hybrid=False):
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    worker = EmbeddingWorker(database, configuration, model)
    actors = seed(database, configuration, worker, fixture["documents"])
    prepared = []
    for case in fixture["queries"]:
        start = perf_counter()
        vector = model.encode([normalize_query(case["query"])])[0]
        prepared.append((case, vector, (perf_counter() - start) * 1000))
    with database.sessions() as db:
        counts = db.execute(text("SELECT (SELECT count(*) FROM documents), (SELECT count(*) FROM embedding_passages)")).one()
        version = db.scalar(text("SELECT extversion FROM pg_extension WHERE extname='vector'"))
        if hybrid:
            keyword, keyword_rows = rankings(db, actors, prepared, "keyword")
            combined, combined_rows = rankings(db, actors, prepared, "hybrid")
            return {"model": MODEL_ID, "revision": MODEL_REVISION, "preprocessing": PREPROCESSING_VERSION,
                    "document_count": counts[0], "passage_count": counts[1], "pgvector_version": version,
                    "query_count": len(prepared), "keyword": keyword, "hybrid": combined,
                    "queries": [{"keyword": a, "hybrid": b} for a, b in zip(keyword_rows, combined_rows, strict=True)]}
        exact, exact_rows = rankings(db, actors, prepared, "exact")
    started = perf_counter()
    with database.engine.begin() as connection:
        connection.execute(text(f"CREATE INDEX {INDEX} ON embedding_passages USING hnsw (embedding vector_cosine_ops)"))
    build_ms = round((perf_counter() - started) * 1000, 3)
    with database.engine.begin() as connection:
        connection.execute(text("ANALYZE embedding_passages"))
    with database.sessions() as db:
        approximate, ann_rows = rankings(db, actors, prepared, "hnsw")
    overlap = statistics.mean(len(set(a["ranked"]) & set(b["ranked"])) / max(1, len(a["ranked"]))
                              for a, b in zip(exact_rows, ann_rows, strict=True))
    return {"model": MODEL_ID, "revision": MODEL_REVISION, "preprocessing": PREPROCESSING_VERSION,
            "document_count": counts[0], "passage_count": counts[1], "pgvector_version": version,
            "query_count": len(prepared), "hnsw_build_ms": build_ms, "hnsw_overlap_at_5": round(overlap, 4),
            "exact": exact, "hnsw": approximate,
            "queries": [{"exact": a, "hnsw": b} for a, b in zip(exact_rows, ann_rows, strict=True)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--hybrid", action="store_true", help="Measure keyword and hybrid without rerunning Phase 4.")
    args = parser.parse_args()
    server = make_url(os.environ["NEXUSRAG_TEST_SERVER_URL"])
    if (server.drivername != "postgresql+psycopg" or server.host not in {"127.0.0.1", "localhost", "::1"}
            or server.database != "postgres" or server.query):
        raise ValueError("The evaluation requires a loopback PostgreSQL maintenance database.")
    name = "nexusrag_eval_" + uuid4().hex
    admin = create_engine(server, isolation_level="AUTOCOMMIT", hide_parameters=True)
    database = Database(server.set(database=name))
    created = False
    try:
        with admin.connect() as connection:
            connection.execute(text(f"CREATE DATABASE {name}"))
            created = True
        with database.engine.connect() as connection:
            config = Config(str(ROOT / "backend" / "alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        settings = Settings(_env_file=None, embeddings_enabled=True)
        report = evaluate(database, EmbeddingModel(settings), settings, hybrid=args.hybrid)
        if args.output:
            args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({key: value for key, value in report.items() if key != "queries"}, indent=2))
    finally:
        database.close()
        try:
            if created:
                with admin.connect() as connection:
                    connection.execute(text(f"DROP DATABASE {name}"))
        finally:
            admin.dispose()


if __name__ == "__main__":
    main()
