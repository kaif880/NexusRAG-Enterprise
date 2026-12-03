import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import sleep
from uuid import UUID, uuid4, uuid5

from sqlalchemy import delete, insert, or_, select

from nexusrag.config.settings import Settings
from nexusrag.embeddings.model import EmbeddingFailure, EmbeddingModel, Span
from nexusrag.models.documents import Document, DocumentChunk
from nexusrag.models.embeddings import EmbeddingJob, EmbeddingPassage
from nexusrag.repositories.database import Database
from nexusrag.repositories.embedding_queries import database_ready, enqueue_current, profile
from nexusrag.services.audit import record_event

LEASE = timedelta(minutes=3)
LOGGER = logging.getLogger("nexusrag.embedding_worker")


@dataclass(frozen=True)
class Claim:
    job_id: UUID
    version_id: UUID
    token: UUID


class EmbeddingWorker:
    def __init__(self, database: Database, settings: Settings, model: EmbeddingModel):
        self.database = database
        self.settings = settings
        self.model = model

    def claim(self) -> Claim | None:
        now = datetime.now(UTC)
        with self.database.sessions.begin() as db:
            enqueue_current(db, 100)
            job = db.scalar(select(EmbeddingJob).join(
                Document, Document.current_version_id == EmbeddingJob.version_id,
            ).where(
                Document.archived_at.is_(None), *profile(),
                or_(EmbeddingJob.state == "pending", EmbeddingJob.lease_until < now),
            ).order_by(EmbeddingJob.created_at, EmbeddingJob.id).limit(1).with_for_update(of=EmbeddingJob, skip_locked=True))
            if job is None:
                return None
            db.execute(delete(EmbeddingPassage).where(EmbeddingPassage.job_id == job.id))
            if job.attempts >= self.settings.embedding_max_attempts:
                self.finish(db, job, "failed", "embedding_attempts_exhausted")
                return None
            token = uuid4()
            job.state = "processing"
            job.attempts += 1
            job.passage_count = 0
            job.error_code = None
            job.lease_token = token
            job.lease_until = now + LEASE
            job.updated_at = now
            return Claim(job.id, job.version_id, token)

    @staticmethod
    def finish(db, job, state: str, error: str | None = None) -> None:
        job.state = state
        job.error_code = error
        job.lease_token = None
        job.lease_until = None
        job.updated_at = datetime.now(UTC)
        record_event(db, uuid4(), f"embedding_{state}", "success" if state == "ready" else "failure", target_id=job.version_id)

    @staticmethod
    def lock_lease(db, claim: Claim) -> EmbeddingJob:
        job = db.scalar(select(EmbeddingJob).where(
            EmbeddingJob.id == claim.job_id, EmbeddingJob.lease_token == claim.token,
            EmbeddingJob.lease_until > datetime.now(UTC),
        ).with_for_update())
        if job is None:
            raise EmbeddingFailure("embedding_lease_expired")
        return job

    def store_batch(self, claim: Claim, batch: list[tuple[UUID, int, Span]]) -> None:
        vectors = self.model.encode([span.text for _, _, span in batch])
        with self.database.sessions.begin() as db:
            job = self.lock_lease(db, claim)
            rows = [
                {"id": uuid5(claim.job_id, f"{chunk_id}:{position}"), "job_id": claim.job_id,
                 "version_id": claim.version_id, "chunk_id": chunk_id, "position": position,
                 "start_offset": span.start, "end_offset": span.end, "token_count": span.tokens, "embedding": vector}
                for (chunk_id, position, span), vector in zip(batch, vectors, strict=True)
            ]
            db.execute(insert(EmbeddingPassage), rows)
            job.passage_count += len(rows)
            job.updated_at = datetime.now(UTC)
            job.lease_until = job.updated_at + LEASE

    def process(self, claim: Claim) -> None:
        batch = []
        last_position = -1
        while True:
            with self.database.sessions() as db:
                page = db.execute(select(DocumentChunk.id, DocumentChunk.position, DocumentChunk.text).where(
                    DocumentChunk.version_id == claim.version_id, DocumentChunk.position > last_position,
                ).order_by(DocumentChunk.position).limit(64)).all()
            if not page:
                break
            for chunk_id, last_position, source in page:
                for index, span in enumerate(self.model.prepare(source)):
                    batch.append((chunk_id, index, span))
                    if len(batch) == self.model.batch_size:
                        self.store_batch(claim, batch)
                        batch.clear()
        if batch:
            self.store_batch(claim, batch)
        with self.database.sessions.begin() as db:
            job = self.lock_lease(db, claim)
            if not job.passage_count:
                raise EmbeddingFailure("empty_embedding_input")
            self.finish(db, job, "ready")

    def run_once(self) -> bool:
        claim = self.claim()
        if claim is None:
            return False
        try:
            self.process(claim)
        except EmbeddingFailure as error:
            if error.code != "embedding_lease_expired":
                with self.database.sessions.begin() as db:
                    job = db.scalar(select(EmbeddingJob).where(
                        EmbeddingJob.id == claim.job_id, EmbeddingJob.lease_token == claim.token,
                    ).with_for_update())
                    if job is not None:
                        db.execute(delete(EmbeddingPassage).where(EmbeddingPassage.job_id == claim.job_id))
                        job.passage_count = 0
                        self.finish(db, job, "failed", error.code)
        return True


def main() -> int:
    settings = Settings()
    url = settings.db_url()
    if not settings.embeddings_enabled or url is None:
        print("Enable embeddings and configure PostgreSQL before starting the embedding worker.", flush=True)
        return 1
    database = Database(url)
    try:
        with database.sessions() as db:
            if not database_ready(db):
                print("Apply the pgvector embedding migration before starting the embedding worker.", flush=True)
                return 1
        print("NexusRAG embedding worker started.", flush=True)
        worker = EmbeddingWorker(database, settings, EmbeddingModel(settings))
        while True:
            try:
                if not worker.run_once():
                    sleep(2)
            except Exception as error:
                LOGGER.error("Embedding worker database operation failed (%s).", type(error).__name__)
                sleep(3)
    except KeyboardInterrupt:
        return 0
    finally:
        database.close()


if __name__ == "__main__":
    raise SystemExit(main())
