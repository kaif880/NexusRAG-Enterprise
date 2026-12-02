import hashlib
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import islice
from pathlib import Path
from time import monotonic, sleep
from uuid import UUID, uuid4, uuid5

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import SQLAlchemyError

from nexusrag.config.settings import Settings
from nexusrag.errors import ApiError
from nexusrag.models.documents import Document, DocumentChunk, DocumentVersion, IngestionJob
from nexusrag.repositories.database import Database
from nexusrag.repositories.document_storage import DocumentStorage, lock_storage
from nexusrag.services.audit import record_event

PARSER_ERRORS = {
    "invalid_encoding", "malformed_csv", "archive_limit", "unsafe_archive", "invalid_docx",
    "extraction_limit", "encrypted_pdf", "ocr_required", "empty_document",
    "corrupt_document", "parser_unavailable",
}


@dataclass(frozen=True)
class Claim:
    job_id: UUID
    version_id: UUID
    document_id: UUID
    token: UUID
    format: str
    checksum: str
    size: int


class Worker:
    def __init__(self, database: Database, settings: Settings):
        self.database = database
        self.settings = settings
        self.storage = DocumentStorage(settings.document_storage_dir)
        self.next_sweep = 0.0

    def claim(self) -> Claim | None:
        now = datetime.now(UTC)
        with self.database.sessions() as db:
            job = db.scalar(select(IngestionJob).where(or_(
                IngestionJob.state == "pending",
                (IngestionJob.state == "processing") & (IngestionJob.lease_until <= now),
            )).order_by(IngestionJob.created_at, IngestionJob.id).limit(1).with_for_update(skip_locked=True))
            if job is None:
                return None
            version = db.get(DocumentVersion, job.version_id)
            if job.attempts >= self.settings.document_max_attempts:
                self.mark_finished(job, "attempt_limit", now)
                record_event(db, job.request_id, "ingestion_failed", "failure", target_id=version.document_id)
                db.commit()
                return None
            token = uuid4()
            job.state, job.stage = "processing", "extracting"
            job.lease_token = token
            job.lease_until = now + timedelta(seconds=self.settings.document_parse_seconds + 60)
            job.updated_at = now
            job.error_code = None
            job.attempts += 1
            claim = Claim(job.id, version.id, version.document_id, token, version.format, version.checksum, version.size_bytes)
            db.commit()
            return claim

    def parse(self, claim: Claim) -> dict:
        try:
            path = self.storage.original(claim.version_id, claim.size)
            with path.open("rb") as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() != claim.checksum:
                    return {"error": "original_changed"}
        except (ApiError, OSError):
            return {"error": "original_unavailable"}

        # Keep database and signing credentials out of the parser environment.
        environment = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP") if key in os.environ}
        try:
            result = subprocess.run(
                [
                    sys.executable, "-m", "nexusrag.ingestion.parse_child", str(path), claim.format,
                    str(self.settings.document_chunk_size), str(self.settings.document_chunk_overlap),
                ],
                cwd=Path(__file__).resolve().parents[2], env=environment,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=self.settings.document_parse_seconds, check=False,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            if result.returncode or len(result.stdout) > 12_000_000:
                return {"error": "extraction_limit"}
            payload = json.loads(result.stdout)
            if "error" in payload:
                return {"error": payload["error"] if payload["error"] in PARSER_ERRORS else "corrupt_document"}
            return payload
        except subprocess.TimeoutExpired:
            return {"error": "processing_timeout"}
        except (OSError, ValueError):
            return {"error": "parser_unavailable"}

    @staticmethod
    def mark_finished(job: IngestionJob, error: str | None, now: datetime) -> None:
        job.state = "failed" if error else "ready"
        job.stage = "failed" if error else "complete"
        job.error_code = error
        job.updated_at = job.finished_at = now
        job.lease_token = job.lease_until = None

    def finish(self, claim: Claim, result: dict) -> bool:
        now = datetime.now(UTC)
        error = result.get("error")
        if not error:
            with self.database.sessions() as db:
                job = db.get(IngestionJob, claim.job_id, with_for_update=True)
                if job.lease_token != claim.token:
                    return False
                job.stage, job.updated_at = "publishing", now
                db.commit()

        with self.database.sessions() as db:
            document = db.get(Document, claim.document_id, with_for_update=True)
            job = db.get(IngestionJob, claim.job_id, with_for_update=True)
            if job.lease_token != claim.token:
                return False
            version = db.get(DocumentVersion, claim.version_id)
            if not error:
                db.execute(delete(DocumentChunk).where(DocumentChunk.version_id == version.id))
                db.add_all([
                    DocumentChunk(
                        id=uuid5(version.id, str(index)), version_id=version.id, position=index,
                        text=chunk["text"], source=chunk["source"],
                    )
                    for index, chunk in enumerate(result["chunks"])
                ])
                version.preview_text = result["preview"]
                version.preview_truncated = result["truncated"]
                current = db.get(DocumentVersion, document.current_version_id) if document.current_version_id else None
                if document.archived_at is None and (current is None or version.number > current.number):
                    document.current_version_id = version.id
                    record_event(db, job.request_id, "document_version_published", "success", target_id=document.id)
            self.mark_finished(job, error, now)
            record_event(
                db, job.request_id, "ingestion_failed" if error else "ingestion_ready",
                "failure" if error else "success", target_id=document.id,
            )
            db.commit()
            return True

    def run_once(self) -> bool:
        claim = self.claim()
        if claim is None:
            return False
        self.finish(claim, self.parse(claim))
        return True

    def sweep_orphans(self) -> None:
        if monotonic() < self.next_sweep:
            return
        self.next_sweep = monotonic() + 3600
        if not self.storage.root.is_dir():
            return
        cutoff = datetime.now(UTC).timestamp() - 86400
        # Bound filesystem and database work per pass. Never remove files referenced by an existing version.
        for path in islice(self.storage.root.glob("*.blob"), 1000):
            try:
                if path.is_symlink() or path.stat().st_mtime > cutoff or len(path.stem) != 32:
                    continue
                version_id = UUID(hex=path.stem)
            except (OSError, ValueError):
                continue
            with self.database.sessions() as db:
                if lock_storage(db, version_id, blocking=False) and db.get(DocumentVersion, version_id) is None:
                    self.storage.discard(version_id)


def main() -> int:
    settings = Settings()
    url = settings.db_url()
    if url is None:
        print("Set NEXUSRAG_DATABASE_URL before starting the ingestion worker.", file=sys.stderr)
        return 1
    database = Database(url)
    try:
        worker = Worker(database, settings)
        print("NexusRAG ingestion worker started.", flush=True)
        while True:
            try:
                worker.sweep_orphans()
                if worker.run_once():
                    continue
            except SQLAlchemyError:
                print("Document queue unavailable. Check the database and migrations.", file=sys.stderr, flush=True)
                sleep(5)
            sleep(1)
    except KeyboardInterrupt:
        return 0
    finally:
        database.close()


if __name__ == "__main__":
    raise SystemExit(main())
