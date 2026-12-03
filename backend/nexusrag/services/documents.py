from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from nexusrag.config.settings import Settings
from nexusrag.errors import ApiError
from nexusrag.models.documents import Document, DocumentAccess, DocumentChunk, DocumentCollection, DocumentVersion, IngestionJob
from nexusrag.models.identity import User
from nexusrag.repositories import document_queries as queries
from nexusrag.repositories.document_storage import DocumentStorage, Upload, lock_storage
from nexusrag.schemas.documents import (
    ChunkView, CollectionCreate, CollectionEdit, DocumentPermissions, DocumentStats, JobState, Scope,
    UploadReceipt, Visibility,
)
from nexusrag.schemas.identity import Page
from nexusrag.services.audit import record_event
from nexusrag.services.identity import require_department


def write_scope(db: Session, actor: User, scope: Scope, request_id: UUID) -> None:
    if scope.visibility == Visibility.DEPARTMENT:
        if scope.department_id is None:
            raise ApiError(422, "department_required", "Choose a department for this scope.")
        if not queries.is_admin(actor) and actor.department_id != scope.department_id:
            record_event(db, request_id, "document_scope_denied", "denied", actor_id=actor.id)
            db.commit()
            raise ApiError(403, "department_scope_denied", "Choose your assigned department.")
        require_department(db, scope.department_id)
    elif scope.department_id is not None:
        raise ApiError(422, "unexpected_department", "This scope does not accept a department.")
    if scope.visibility == Visibility.ORGANIZATION and not queries.is_admin(actor):
        record_event(db, request_id, "document_scope_denied", "denied", actor_id=actor.id)
        db.commit()
        raise ApiError(403, "organization_scope_denied", "An administrator must publish organization-wide content.")


def within_collection(collection: DocumentCollection, scope: Scope) -> None:
    if collection.visibility == "organization" or scope.visibility == Visibility.PRIVATE:
        return
    if collection.visibility == "department" and scope.department_id == collection.department_id:
        return
    raise ApiError(422, "collection_scope_mismatch", "Choose a visibility compatible with the collection.")


def list_collections(db: Session, actor: User, limit: int, offset: int):
    query = select(DocumentCollection).where(queries.scope_query(DocumentCollection, actor))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(DocumentCollection.name, DocumentCollection.id).limit(limit).offset(offset))
    return Page(items=[queries.collection_view(row, actor) for row in rows], total=total, limit=limit, offset=offset)


def create_collection(db: Session, actor: User, body: CollectionCreate, request_id: UUID):
    write_scope(db, actor, body, request_id)
    item = DocumentCollection(
        name=body.name, description=body.description, owner_id=actor.id,
        visibility=body.visibility, department_id=body.department_id,
    )
    db.add(item)
    db.flush()
    record_event(db, request_id, "collection_created", "success", actor_id=actor.id, target_id=item.id)
    db.commit()
    return queries.collection_view(item, actor)


def update_collection(db: Session, actor: User, item_id: UUID, body: CollectionEdit, request_id: UUID):
    item = queries.scoped_collection(db, actor, item_id, request_id, lock=True)
    if not queries.can_manage(item, actor):
        queries.denied(db, actor, request_id, item.id)
    item.name, item.description = body.name, body.description
    record_event(db, request_id, "collection_updated", "success", actor_id=actor.id, target_id=item.id)
    db.commit()
    return queries.collection_view(item, actor)


def list_documents(
    db: Session, actor: User, limit: int, offset: int, *, q: str | None = None,
    collection_id: UUID | None = None, visibility: Visibility | None = None,
    state: JobState | None = None, archived: bool = False,
):
    query = queries.document_rows(actor).where(Document.archived_at.is_not(None) if archived else Document.archived_at.is_(None))
    if q and q.strip():
        term = q.strip()
        query = query.where(Document.title.icontains(term, autoescape=True) | DocumentVersion.filename.icontains(term, autoescape=True))
    if collection_id:
        query = query.where(Document.collection_id == collection_id)
    if visibility:
        query = query.where(Document.visibility == visibility)
    if state:
        query = query.where(IngestionJob.state == state)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(Document.created_at.desc(), Document.id).limit(limit).offset(offset))
    return Page(items=[queries.document_view(row, actor) for row in rows], total=total, limit=limit, offset=offset)


def stats(db: Session, actor: User) -> DocumentStats:
    rows = queries.document_rows(actor).where(Document.archived_at.is_(None)).with_only_columns(
        Document.current_version_id, IngestionJob.state,
    ).subquery()
    total, ready, recent, failed = db.execute(select(
        func.count(), func.count().filter(rows.c.current_version_id.is_not(None)),
        func.count().filter(rows.c.state.in_(["pending", "processing"])),
        func.count().filter(rows.c.state == "failed"),
    ).select_from(rows)).one()
    return DocumentStats(documents=total, ready=ready, processing=recent, failed=failed)


def details(db: Session, actor: User, document_id: UUID, request_id: UUID, *, audit_denial: bool = True):
    row = db.execute(queries.document_rows(actor).where(Document.id == document_id)).one_or_none()
    if row is None:
        if audit_denial:
            queries.denied(db, actor, request_id, document_id)
        raise ApiError(404, "document_resource_not_found", "The requested document resource was not found.")
    return queries.document_view(row, actor)


def duplicates(db: Session, item: Document, checksum: str) -> bool:
    in_scope = (
        (Document.collection_id == item.collection_id) & (Document.visibility == item.visibility)
        & Document.department_id.is_not_distinct_from(item.department_id) & Document.archived_at.is_(None)
    )
    if item.visibility == "private":
        in_scope = in_scope & (Document.owner_id == item.owner_id)
    return db.scalar(select(DocumentVersion.id).join(Document, Document.id == DocumentVersion.document_id).where(
        DocumentVersion.checksum == checksum, (Document.id == item.id) | in_scope,
    ).limit(1)) is not None


def upload(
    db: Session, settings: Settings, actor: User, request_id: UUID, uploads: list[Upload],
    *, collection_id: UUID | None = None, scope: Scope | None = None, document_id: UUID | None = None,
):
    storage = DocumentStorage(settings.document_storage_dir)
    if document_id is not None:
        accessible = queries.scoped_document(db, actor, document_id, request_id)
        collection = queries.scoped_collection(db, actor, accessible.collection_id, request_id, lock=True)
        item = queries.scoped_document(db, actor, document_id, request_id, lock=True)
        if not queries.can_manage(item, actor):
            queries.denied(db, actor, request_id, document_id)
        if item.archived_at is not None:
            raise ApiError(409, "document_archived", "Archived documents cannot accept replacements.")
        latest = db.scalar(select(func.max(DocumentVersion.number)).where(DocumentVersion.document_id == item.id)) or 0
    else:
        if collection_id is None or scope is None:
            raise ApiError(422, "collection_required", "Choose a collection and visibility.")
        collection = queries.scoped_collection(db, actor, collection_id, request_id, lock=True)
        write_scope(db, actor, scope, request_id)
        within_collection(collection, scope)
    paths, versions, documents = [], [], []
    committing = False
    try:
        for file in uploads:
            version_id = uuid4()
            lock_storage(db, version_id)
            stored = storage.write(version_id, file, settings.document_max_bytes)
            paths.append(version_id)
            if document_id is None:
                item = Document(
                    collection_id=collection.id, title=stored.filename, owner_id=actor.id,
                    visibility=scope.visibility, department_id=scope.department_id,
                )
                db.add(item)
                db.flush()
            if duplicates(db, item, stored.checksum):
                raise ApiError(409, "duplicate_document", "A version with identical content already exists in this scope.")
            version = DocumentVersion(
                id=version_id, document_id=item.id, number=latest + 1 if document_id else 1,
                filename=stored.filename, format=stored.format, checksum=stored.checksum,
                size_bytes=stored.size, uploaded_by=actor.id,
            )
            db.add(version)
            db.flush()
            db.add(IngestionJob(version_id=version.id, request_id=request_id))
            record_event(
                db, request_id, "document_version_uploaded" if document_id else "document_uploaded",
                "success", actor_id=actor.id, target_id=item.id,
            )
            versions.append(version_id)
            documents.append(item.id)
        db.flush()
        committing = True
        db.commit()
    except Exception:
        if not committing:
            for path in paths:
                storage.discard(path)
        db.rollback()
        raise
    return UploadReceipt(document_ids=documents, version_ids=versions)


def versions(db: Session, actor: User, document_id: UUID, request_id: UUID, limit: int, offset: int):
    queries.scoped_document(db, actor, document_id, request_id)
    query = select(DocumentVersion, IngestionJob, User.display_name).select_from(DocumentVersion).join(
        IngestionJob, IngestionJob.version_id == DocumentVersion.id,
    ).join(
        User, User.id == DocumentVersion.uploaded_by,
    ).where(DocumentVersion.document_id == document_id)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(DocumentVersion.number.desc()).limit(limit).offset(offset))
    return Page(items=[queries.version_view(*row) for row in rows], total=total, limit=limit, offset=offset)


def ready_version(db: Session, actor: User, document_id: UUID, version_id: UUID, request_id: UUID):
    queries.scoped_document(db, actor, document_id, request_id)
    version, job, _ = queries.scoped_version(db, document_id, version_id, actor, request_id)
    if job.state != "ready":
        raise ApiError(409, "version_processing", "The selected version is not ready.")
    return version


def chunks(db: Session, actor: User, document_id: UUID, version_id: UUID, request_id: UUID, limit: int, offset: int):
    ready_version(db, actor, document_id, version_id, request_id)
    query = select(DocumentChunk).where(DocumentChunk.version_id == version_id)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(DocumentChunk.position).limit(limit).offset(offset)).all()
    return Page(items=[ChunkView.model_validate(row) for row in rows], total=total, limit=limit, offset=offset)


def source_chunk(db: Session, actor: User, document_id: UUID, version_id: UUID, chunk_id: UUID, request_id: UUID) -> ChunkView:
    ready_version(db, actor, document_id, version_id, request_id)
    chunk = db.scalar(select(DocumentChunk).join(DocumentVersion, DocumentVersion.id == DocumentChunk.version_id).join(
        Document, Document.id == DocumentVersion.document_id,
    ).join(DocumentCollection, DocumentCollection.id == Document.collection_id).where(
        Document.id == document_id, DocumentVersion.id == version_id, DocumentChunk.id == chunk_id,
        queries.scope_query(Document, actor), queries.scope_query(DocumentCollection, actor),
    ))
    if chunk is None:
        queries.denied(db, actor, request_id, chunk_id)
    return ChunkView.model_validate(chunk)


def permissions(db: Session, actor: User, document_id: UUID, request_id: UUID) -> DocumentPermissions:
    item = queries.scoped_document(db, actor, document_id, request_id)
    ids = list(db.scalars(select(DocumentAccess.user_id).where(DocumentAccess.document_id == item.id).order_by(DocumentAccess.user_id)))
    return DocumentPermissions(visibility=item.visibility, department_id=item.department_id, read_user_ids=ids)


def update_permissions(db: Session, actor: User, document_id: UUID, body: DocumentPermissions, request_id: UUID):
    accessible = queries.scoped_document(db, actor, document_id, request_id)
    collection = queries.scoped_collection(db, actor, accessible.collection_id, request_id, lock=True)
    item = queries.scoped_document(db, actor, document_id, request_id, lock=True)
    write_scope(db, actor, body, request_id)
    within_collection(collection, body)
    users = set(body.read_user_ids)
    if users and body.visibility != Visibility.PRIVATE:
        raise ApiError(422, "private_grants_only", "Explicit user grants apply to private documents.")
    if users:
        targets = list(db.scalars(select(User).where(User.id.in_(users), User.is_active.is_(True))))
        if len(targets) != len(users):
            raise ApiError(422, "invalid_grantee", "Choose active user accounts for read access.")
        for target in targets:
            if db.scalar(select(DocumentCollection.id).where(
                DocumentCollection.id == collection.id, queries.scope_query(DocumentCollection, target),
            )) is None:
                raise ApiError(422, "collection_access_required", "Each grantee must have access to the collection.")
    item.visibility, item.department_id = body.visibility, body.department_id
    db.execute(delete(DocumentAccess).where(DocumentAccess.document_id == item.id))
    db.add_all([DocumentAccess(document_id=item.id, user_id=user_id, granted_by=actor.id) for user_id in users])
    record_event(db, request_id, "document_permissions_changed", "success", actor_id=actor.id, target_id=item.id)
    db.commit()
    return permissions(db, actor, document_id, request_id)


def archive(db: Session, actor: User, document_id: UUID, request_id: UUID):
    item = queries.scoped_document(db, actor, document_id, request_id, lock=True)
    if not queries.can_manage(item, actor):
        queries.denied(db, actor, request_id, document_id)
    if item.archived_at is None:
        item.archived_at = datetime.now(UTC)
        record_event(db, request_id, "document_archived", "success", actor_id=actor.id, target_id=item.id)
    db.commit()


def retry(db: Session, actor: User, document_id: UUID, version_id: UUID, request_id: UUID, maximum: int):
    item = queries.scoped_document(db, actor, document_id, request_id, lock=True)
    if not queries.can_manage(item, actor):
        queries.denied(db, actor, request_id, document_id)
    _, existing, _ = queries.scoped_version(db, document_id, version_id, actor, request_id)
    job = db.get(IngestionJob, existing.id, with_for_update=True, populate_existing=True)
    if item.archived_at is not None or job.state != "failed" or job.attempts >= maximum:
        raise ApiError(409, "retry_unavailable", "This version cannot be retried in its current state.")
    job.state, job.stage = "pending", "queued"
    job.error_code = job.finished_at = None
    job.updated_at, job.request_id = datetime.now(UTC), request_id
    record_event(db, request_id, "ingestion_retried", "success", actor_id=actor.id, target_id=document_id)
    db.commit()
    return job
