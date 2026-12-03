from uuid import UUID

from sqlalchemy import and_, exists, or_, select, true
from sqlalchemy.orm import Session

from nexusrag.errors import ApiError
from nexusrag.models.documents import Document, DocumentAccess, DocumentChunk, DocumentCollection, DocumentVersion, IngestionJob
from nexusrag.models.identity import User
from nexusrag.schemas.documents import CollectionView, DocumentView, JobView, VersionView
from nexusrag.security.permissions import RoleCode
from nexusrag.services.audit import record_event


def is_admin(actor: User) -> bool:
    return any(role.code == RoleCode.ADMIN for role in actor.roles)


def can_manage(item: Document | DocumentCollection, actor: User) -> bool:
    if is_admin(actor):
        return True
    if not any(role.code == RoleCode.IT_ENGINEER for role in actor.roles):
        return False
    return (
        item.visibility == "private" and item.owner_id == actor.id
        or item.visibility == "department" and item.department_id == actor.department_id
    )


def scope_query(model, actor: User):
    if is_admin(actor):
        return true()
    private_access = model.owner_id == actor.id
    if model is Document:
        private_access = or_(private_access, exists().where(
            DocumentAccess.document_id == Document.id, DocumentAccess.user_id == actor.id,
        ))
    return or_(
        model.visibility == "organization",
        and_(model.visibility == "department", model.department_id == actor.department_id),
        and_(model.visibility == "private", private_access),
    )


def published_search_filters(actor: User, collection_id=None, document_id=None):
    predicates = [
        Document.archived_at.is_(None), IngestionJob.state == "ready",
        scope_query(Document, actor), scope_query(DocumentCollection, actor),
    ]
    if collection_id is not None:
        predicates.append(Document.collection_id == collection_id)
    if document_id is not None:
        predicates.append(Document.id == document_id)
    return predicates


def published_chunks(db: Session, actor: User, chunk_ids):
    rows = db.execute(select(
        Document.id.label("document_id"), Document.title, DocumentChunk.id.label("chunk_id"),
        DocumentChunk.version_id, DocumentChunk.text, DocumentChunk.source,
    ).select_from(DocumentChunk).join(
        Document, Document.current_version_id == DocumentChunk.version_id,
    ).join(DocumentCollection, Document.collection_id == DocumentCollection.id).join(
        IngestionJob, IngestionJob.version_id == DocumentChunk.version_id,
    ).where(*published_search_filters(actor), DocumentChunk.id.in_(chunk_ids))).mappings()
    return {row["chunk_id"]: row for row in rows}


def denied(db: Session, actor: User, request_id: UUID, item_id: UUID):
    record_event(db, request_id, "document_access_denied", "denied", actor_id=actor.id, target_id=item_id)
    db.commit()
    raise ApiError(404, "document_resource_not_found", "The requested document resource was not found.")


def scoped_collection(db: Session, actor: User, item_id: UUID, request_id: UUID, *, lock: bool = False):
    query = select(DocumentCollection).where(DocumentCollection.id == item_id, scope_query(DocumentCollection, actor))
    item = db.scalar(query.with_for_update() if lock else query)
    if item is None:
        denied(db, actor, request_id, item_id)
    return item


def scoped_document(db: Session, actor: User, item_id: UUID, request_id: UUID, *, lock: bool = False):
    query = select(Document).join(DocumentCollection).where(
        Document.id == item_id, scope_query(Document, actor), scope_query(DocumentCollection, actor),
    )
    item = db.scalar(query.with_for_update(of=Document) if lock else query)
    if item is None:
        denied(db, actor, request_id, item_id)
    return item


def scoped_version(db: Session, document_id: UUID, version_id: UUID, actor: User, request_id: UUID):
    query = select(DocumentVersion, IngestionJob, User.display_name).select_from(DocumentVersion).join(
        IngestionJob, IngestionJob.version_id == DocumentVersion.id,
    ).join(
        User, User.id == DocumentVersion.uploaded_by,
    ).where(DocumentVersion.id == version_id, DocumentVersion.document_id == document_id)
    row = db.execute(query).one_or_none()
    if row is None:
        denied(db, actor, request_id, version_id)
    return row


def collection_view(item: DocumentCollection, actor: User) -> CollectionView:
    return CollectionView(
        id=item.id, name=item.name, description=item.description, owner_id=item.owner_id,
        visibility=item.visibility, department_id=item.department_id,
        created_at=item.created_at, can_manage=can_manage(item, actor),
    )


def version_view(version: DocumentVersion, job: IngestionJob, uploader: str) -> VersionView:
    return VersionView(
        id=version.id, number=version.number, filename=version.filename, format=version.format,
        checksum=version.checksum, size_bytes=version.size_bytes, uploader=uploader,
        uploaded_by=version.uploaded_by, created_at=version.created_at, processing=JobView.model_validate(job),
    )


def document_rows(actor: User):
    latest = select(DocumentVersion.id).where(DocumentVersion.document_id == Document.id).order_by(
        DocumentVersion.number.desc(),
    ).limit(1).correlate(Document).scalar_subquery()
    return select(Document, DocumentVersion, IngestionJob, User.display_name).join(
        DocumentCollection, Document.collection_id == DocumentCollection.id,
    ).join(DocumentVersion, DocumentVersion.id == latest).join(
        IngestionJob, IngestionJob.version_id == DocumentVersion.id,
    ).join(User, User.id == DocumentVersion.uploaded_by).where(
        scope_query(Document, actor), scope_query(DocumentCollection, actor),
    )


def document_view(row, actor: User) -> DocumentView:
    item, version, job, uploader = row
    return DocumentView(
        id=item.id, collection_id=item.collection_id, title=item.title,
        visibility=item.visibility, department_id=item.department_id, owner_id=item.owner_id,
        created_at=item.created_at, archived_at=item.archived_at, current_version_id=item.current_version_id,
        latest=version_view(version, job, uploader), can_manage=can_manage(item, actor),
    )
