from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from anyio import fail_after, to_thread
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect

from nexusrag.api.dependencies import AuthSettings, Db, request_id, require_permission
from nexusrag.errors import ApiError
from nexusrag.models.identity import User
from nexusrag.repositories import document_queries as queries
from nexusrag.repositories.document_storage import MIME_TYPES, DocumentStorage, Upload
from nexusrag.schemas.documents import (
    ChunkView, CollectionCreate, CollectionEdit, CollectionView, DocumentPermissions, DocumentStats,
    DocumentView, JobState, JobView, Scope, TextPreview, UploadLimits, UploadReceipt, VersionView, Visibility,
)
from nexusrag.schemas.identity import Page
from nexusrag.security.permissions import Permission
from nexusrag.services import documents
from nexusrag.services.audit import record_event

router = APIRouter(tags=["Documents"])
Read = Annotated[User, Depends(require_permission(Permission.DOCUMENT_READ))]
Manage = Annotated[User, Depends(require_permission(Permission.DOCUMENT_MANAGE))]
AccessAdmin = Annotated[User, Depends(require_permission(Permission.DOCUMENT_PERMISSIONS))]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100000)]
UPLOAD_SCHEMA = {"requestBody": {"required": True, "content": {"multipart/form-data": {
    "schema": {"type": "object", "required": ["files"], "properties": {
        "files": {"type": "array", "items": {"type": "string", "format": "binary"}},
    }},
}}}}


class BoundedMultipart(MultiPartParser):
    def __init__(self, headers, stream, max_files: int, max_file_bytes: int):
        super().__init__(headers, stream, max_files=max_files, max_fields=0)
        self.max_file_bytes = max_file_bytes
        self.part_bytes = 0

    def on_part_begin(self) -> None:
        super().on_part_begin()
        self.part_bytes = 0

    def on_part_data(self, data: bytes, start: int, end: int) -> None:
        self.part_bytes += end - start
        if self.part_bytes > self.max_file_bytes:
            raise MultiPartException("file_limit")
        super().on_part_data(data, start, end)


@router.get("/collections")
def list_collections(db: Db, actor: Read, limit: Limit = 50, offset: Offset = 0) -> Page[CollectionView]:
    return documents.list_collections(db, actor, limit, offset)


@router.post("/collections", status_code=201)
def create_collection(body: CollectionCreate, request: Request, db: Db, actor: Manage) -> CollectionView:
    return documents.create_collection(db, actor, body, request_id(request))


@router.patch("/collections/{collection_id}")
def update_collection(collection_id: UUID, body: CollectionEdit, request: Request, db: Db, actor: Manage) -> CollectionView:
    return documents.update_collection(db, actor, collection_id, body, request_id(request))


@router.get("/documents/limits")
def limits(settings: AuthSettings, _actor: Read) -> UploadLimits:
    return UploadLimits(
        max_file_bytes=settings.document_max_bytes, max_files=settings.document_batch_limit,
        formats=list(MIME_TYPES),
    )


@router.get("/documents/stats")
def stats(db: Db, actor: Read) -> DocumentStats:
    return documents.stats(db, actor)


@router.get("/documents")
def list_documents(
    db: Db, actor: Read, q: Annotated[str | None, Query(max_length=120)] = None,
    collection_id: UUID | None = None, visibility: Visibility | None = None, state: JobState | None = None,
    archived: bool = False, limit: Limit = 20, offset: Offset = 0,
) -> Page[DocumentView]:
    return documents.list_documents(
        db, actor, limit, offset, q=q, collection_id=collection_id,
        visibility=visibility, state=state, archived=archived,
    )


async def accept_upload(
    request: Request, db: Db, actor: Manage, settings: AuthSettings, files: int, **args,
):
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "multipart/form-data":
        raise ApiError(415, "multipart_required", "Send the upload as multipart form data.")
    maximum = settings.document_max_bytes * files + 65536
    length = request.headers.get("content-length")
    if length is not None:
        if not length.isdecimal() or len(length) > 12:
            raise ApiError(400, "invalid_content_length", "The upload length is invalid.")
        if int(length) > maximum:
            raise ApiError(413, "upload_too_large", "The upload exceeds the request size limit.")

    async def bounded_stream():
        size = 0
        async for block in request.stream():
            size += len(block)
            if size > maximum:
                raise MultiPartException("request_limit")
            yield block

    try:
        with fail_after(60):
            data = await BoundedMultipart(request.headers, bounded_stream(), files, settings.document_max_bytes).parse()
    except (TimeoutError, ClientDisconnect):
        raise ApiError(408, "upload_interrupted", "The upload did not finish in time.") from None
    except MultiPartException as exc:
        if exc.message == "file_limit":
            raise ApiError(413, "file_too_large", "A file exceeds the configured upload limit.") from None
        if exc.message == "request_limit":
            raise ApiError(413, "upload_too_large", "The upload exceeds the request size limit.") from None
        raise ApiError(400, "invalid_upload", "Check the upload form and maximum files per request.") from None
    try:
        parts = data.multi_items()
        if not parts or any(key != "files" or not isinstance(value, UploadFile) for key, value in parts):
            raise ApiError(422, "files_required", "Include files in the upload.")
        uploads = [Upload(value.filename or "", value.content_type or "", value.file) for _, value in parts]
        return await to_thread.run_sync(lambda: documents.upload(db, settings, actor, request_id(request), uploads, **args))
    finally:
        await data.close()


@router.post("/documents", status_code=202, openapi_extra=UPLOAD_SCHEMA)
async def upload(
    request: Request, db: Db, actor: Manage, settings: AuthSettings, collection_id: UUID,
    visibility: Visibility, department_id: UUID | None = None,
) -> UploadReceipt:
    return await accept_upload(
        request, db, actor, settings, settings.document_batch_limit,
        collection_id=collection_id, scope=Scope(visibility=visibility, department_id=department_id),
    )


@router.get("/documents/{document_id}")
def details(document_id: UUID, request: Request, db: Db, actor: Read) -> DocumentView:
    return documents.details(db, actor, document_id, request_id(request))


@router.get("/documents/{document_id}/versions")
def versions(
    document_id: UUID, request: Request, db: Db, actor: Read, limit: Limit = 20, offset: Offset = 0,
) -> Page[VersionView]:
    return documents.versions(db, actor, document_id, request_id(request), limit, offset)


@router.post("/documents/{document_id}/versions", status_code=202, openapi_extra=UPLOAD_SCHEMA)
async def replace(document_id: UUID, request: Request, db: Db, actor: Manage, settings: AuthSettings) -> UploadReceipt:
    return await accept_upload(request, db, actor, settings, 1, document_id=document_id)


@router.get("/documents/{document_id}/versions/{version_id}")
def version_details(document_id: UUID, version_id: UUID, request: Request, db: Db, actor: Read) -> VersionView:
    queries.scoped_document(db, actor, document_id, request_id(request))
    return queries.version_view(*queries.scoped_version(db, document_id, version_id, actor, request_id(request)))


@router.get("/documents/{document_id}/versions/{version_id}/status")
def status(document_id: UUID, version_id: UUID, request: Request, db: Db, actor: Read) -> JobView:
    queries.scoped_document(db, actor, document_id, request_id(request))
    _, job, _ = queries.scoped_version(db, document_id, version_id, actor, request_id(request))
    return JobView.model_validate(job)


@router.get("/documents/{document_id}/versions/{version_id}/preview")
def preview(document_id: UUID, version_id: UUID, request: Request, db: Db, actor: Read) -> TextPreview:
    version = documents.ready_version(db, actor, document_id, version_id, request_id(request))
    return TextPreview(text=version.preview_text or "", truncated=version.preview_truncated)


@router.get("/documents/{document_id}/versions/{version_id}/chunks")
def chunks(
    document_id: UUID, version_id: UUID, request: Request, db: Db, actor: Read,
    limit: Limit = 20, offset: Offset = 0,
) -> Page[ChunkView]:
    return documents.chunks(db, actor, document_id, version_id, request_id(request), limit, offset)


@router.get("/documents/{document_id}/versions/{version_id}/chunks/{chunk_id}")
def source_chunk(document_id: UUID, version_id: UUID, chunk_id: UUID, request: Request, db: Db, actor: Read) -> ChunkView:
    return documents.source_chunk(db, actor, document_id, version_id, chunk_id, request_id(request))


@router.get("/documents/{document_id}/versions/{version_id}/download")
def download(document_id: UUID, version_id: UUID, request: Request, db: Db, actor: Read, settings: AuthSettings):
    version = documents.ready_version(db, actor, document_id, version_id, request_id(request))
    path = DocumentStorage(settings.document_storage_dir).original(version.id, version.size_bytes)
    return FileResponse(
        path, filename=version.filename, media_type="application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"},
    )


@router.post("/documents/{document_id}/versions/{version_id}/retry", status_code=202)
def retry(
    document_id: UUID, version_id: UUID, request: Request, db: Db, actor: Manage, settings: AuthSettings,
) -> JobView:
    return documents.retry(db, actor, document_id, version_id, request_id(request), settings.document_max_attempts)


@router.get("/documents/{document_id}/permissions")
def permissions(document_id: UUID, request: Request, db: Db, actor: AccessAdmin) -> DocumentPermissions:
    return documents.permissions(db, actor, document_id, request_id(request))


@router.put("/documents/{document_id}/permissions")
def update_permissions(
    document_id: UUID, body: DocumentPermissions, request: Request, db: Db, actor: AccessAdmin,
) -> DocumentPermissions:
    return documents.update_permissions(db, actor, document_id, body, request_id(request))


@router.post("/documents/{document_id}/archive", status_code=204)
def archive(document_id: UUID, request: Request, db: Db, actor: Manage) -> None:
    documents.archive(db, actor, document_id, request_id(request))
