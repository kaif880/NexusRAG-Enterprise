from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from nexusrag.schemas.identity import Input, Name


class Visibility(StrEnum):
    ORGANIZATION = "organization"
    DEPARTMENT = "department"
    PRIVATE = "private"


class JobState(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class Scope(Input):
    visibility: Visibility
    department_id: UUID | None = None


class CollectionEdit(Input):
    name: Name
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class CollectionCreate(CollectionEdit, Scope):
    pass


class CollectionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str
    owner_id: UUID
    visibility: Visibility
    department_id: UUID | None
    created_at: datetime
    can_manage: bool


class JobView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    state: JobState
    stage: str
    attempts: int
    error_code: str | None
    updated_at: datetime
    finished_at: datetime | None


class VersionView(BaseModel):
    id: UUID
    number: int
    filename: str
    format: str
    checksum: str
    size_bytes: int
    uploader: str
    uploaded_by: UUID
    created_at: datetime
    processing: JobView


class DocumentView(BaseModel):
    id: UUID
    collection_id: UUID
    title: str
    visibility: Visibility
    department_id: UUID | None
    owner_id: UUID
    created_at: datetime
    archived_at: datetime | None
    current_version_id: UUID | None
    latest: VersionView
    can_manage: bool


class DocumentPermissions(Scope):
    read_user_ids: list[UUID] = Field(default_factory=list, max_length=100)


class ChunkView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    position: int
    text: str
    source: dict


class DocumentStats(BaseModel):
    documents: int
    ready: int
    processing: int
    failed: int


class UploadLimits(BaseModel):
    max_file_bytes: int
    max_files: int
    formats: list[str]


class UploadReceipt(BaseModel):
    document_ids: list[UUID]
    version_ids: list[UUID]


class TextPreview(BaseModel):
    text: str
    truncated: bool
