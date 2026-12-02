import codecs
import hashlib
import os
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from nexusrag.errors import ApiError
from nexusrag.ingestion.parsers import text_encoding

MIME_TYPES = {
    "pdf": {"application/pdf"},
    "docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/zip"},
    "txt": {"text/plain"},
    "csv": {"text/csv", "text/plain", "application/csv", "application/vnd.ms-excel"},
    "md": {"text/markdown", "text/plain", "text/x-markdown"},
}


@dataclass(frozen=True)
class Upload:
    filename: str
    media_type: str
    file: BinaryIO


@dataclass(frozen=True)
class StoredFile:
    filename: str
    format: str
    checksum: str
    size: int


def document_filename(value: str) -> tuple[str, str]:
    name = unicodedata.normalize("NFKC", value).replace("\\", "/").rsplit("/", 1)[-1]
    stem, separator, extension = name.strip().rpartition(".")
    extension = extension.lower()
    if not separator or extension not in MIME_TYPES:
        raise ApiError(415, "unsupported_format", "Choose a PDF, DOCX, TXT, CSV, or Markdown file.")
    clean = "".join(char if char.isalnum() or char in "-_. ()" else "_" for char in stem)
    return (clean.strip(" ._")[:180] or "document") + "." + extension, extension


def check_signature(header: bytes, file_format: str) -> None:
    pdf = header.startswith(b"%PDF-")
    zip_file = header.startswith(b"PK\x03\x04")
    matches = (pdf if file_format == "pdf" else zip_file if file_format == "docx" else not (pdf or zip_file))
    if matches and file_format in {"txt", "csv", "md"}:
        try:
            decoded = codecs.getincrementaldecoder(text_encoding(header))().decode(header)
            matches = "\x00" not in decoded
        except UnicodeError:
            matches = False
    if not matches:
        raise ApiError(415, "signature_mismatch", "The file contents do not match the selected format.")


def lock_storage(db: Session, version_id: UUID, *, blocking: bool = True) -> bool:
    function = "pg_advisory_xact_lock" if blocking else "pg_try_advisory_xact_lock"
    value = db.scalar(text(f"SELECT {function}(:key)"), {"key": version_id.int % (1 << 63)})
    return blocking or bool(value)


class DocumentStorage:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def path(self, version_id: UUID) -> Path:
        path = self.root / (version_id.hex + ".blob")
        if path.is_symlink():
            raise ApiError(503, "storage_unavailable", "Document storage is unavailable.")
        return path

    def write(self, version_id: UUID, upload: Upload, max_bytes: int) -> StoredFile:
        filename, file_format = document_filename(upload.filename)
        media_type = upload.media_type.lower().partition(";")[0].strip()
        if media_type not in {"", "application/octet-stream"} | MIME_TYPES[file_format]:
            raise ApiError(415, "mime_mismatch", "The declared file type does not match its extension.")
        path = self.path(version_id)
        created = False
        try:
            header = upload.file.read(4096)
            if not header:
                raise ApiError(422, "empty_upload", "The uploaded file has no bytes.")
            check_signature(header, file_format)
            self.root.mkdir(parents=True, exist_ok=True)
            checksum = hashlib.sha256()
            size = 0
            with path.open("xb") as target:
                created = True
                block = header
                while block:
                    size += len(block)
                    if size > max_bytes:
                        raise ApiError(413, "file_too_large", "A file exceeds the configured upload limit.")
                    checksum.update(block)
                    target.write(block)
                    block = upload.file.read(64 * 1024)
                target.flush()
                os.fsync(target.fileno())
            return StoredFile(filename, file_format, checksum.hexdigest(), size)
        except OSError:
            if created:
                self.discard(version_id)
            raise ApiError(503, "storage_unavailable", "Document storage is unavailable.") from None
        except ApiError:
            if created:
                self.discard(version_id)
            raise

    def discard(self, version_id: UUID) -> None:
        try:
            self.path(version_id).unlink(missing_ok=True)
        except (ApiError, OSError):
            # A later sweep retries files that remain after a failed write or transaction.
            pass

    def original(self, version_id: UUID, expected_size: int) -> Path:
        try:
            path = self.path(version_id)
            if path.is_file() and path.stat().st_size == expected_size:
                return path
        except (ApiError, OSError):
            pass
        raise ApiError(503, "original_unavailable", "The original file is unavailable.")
