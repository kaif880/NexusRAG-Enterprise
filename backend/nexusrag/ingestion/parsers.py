import csv
import io
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterable, Protocol
from zipfile import ZipFile

from defusedxml.ElementTree import fromstring
from pypdf import PdfReader, apply_configuration

EXTRACTED_LIMIT = 1_200_000
BLOCK_LIMIT = 50_000
XML_LIMIT = 20 * 1024 * 1024
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)\s*#*\s*$")
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"


class ParseFailure(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Block:
    text: str
    source: dict[str, int | str]


class Parser(Protocol):
    def extract(self, path: Path) -> Iterable[Block]: ...


def text_encoding(header: bytes) -> str:
    return "utf-16" if header.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    try:
        text = raw.decode(text_encoding(raw[:4]))
    except UnicodeError:
        raise ParseFailure("invalid_encoding") from None
    if "\x00" in text:
        raise ParseFailure("invalid_encoding")
    return text


def paragraphs(text: str) -> Iterable[tuple[int, str]]:
    lines = text.splitlines()
    start = 0
    group: list[str] = []
    for line_no, line in enumerate(lines, 1):
        if line.strip():
            if not group:
                start = line_no
            group.append(line)
        elif group:
            yield start, "\n".join(group)
            group.clear()
    if group:
        yield start, "\n".join(group)


class TxtParser:
    def extract(self, path: Path) -> Iterable[Block]:
        for number, (line, text) in enumerate(paragraphs(read_text(path)), 1):
            yield Block(text, {"line": line, "paragraph": number})


class MarkdownParser:
    def extract(self, path: Path) -> Iterable[Block]:
        headings: list[tuple[int, str]] = []
        pending: list[str] = []
        paragraph = 0
        start = 0
        for number, line in enumerate([*read_text(path).splitlines(), ""], 1):
            match = HEADING.match(line)
            if (match or not line.strip()) and pending:
                paragraph += 1
                yield Block("\n".join(pending), {
                    "line": start, "paragraph": paragraph,
                    "heading": " / ".join(title for _, title in headings)[-300:],
                })
                pending.clear()
            if match:
                level, title = len(match[1]), match[2].strip()[:150]
                headings = [(depth, name) for depth, name in headings if depth < level]
                headings.append((level, title))
                yield Block(title, {"line": number, "heading": " / ".join(name for _, name in headings)[-300:]})
            elif line.strip():
                if not pending:
                    start = number
                pending.append(line)


class CsvParser:
    def extract(self, path: Path) -> Iterable[Block]:
        rows = csv.reader(io.StringIO(read_text(path), newline=""), strict=True)
        columns = None
        last_line = 0
        try:
            for number, row in enumerate(rows, 1):
                source_line, last_line = last_line + 1, rows.line_num
                if not row:
                    continue
                if columns is None:
                    columns = len(row)
                if len(row) != columns or columns > 300:
                    raise ParseFailure("malformed_csv")
                yield Block(" | ".join(row), {"row": number, "line": source_line})
        except csv.Error:
            raise ParseFailure("malformed_csv") from None


class DocxParser:
    def extract(self, path: Path) -> Iterable[Block]:
        with ZipFile(path) as archive:
            members = archive.infolist()
            if len(members) > 512 or sum(item.file_size for item in members) > XML_LIMIT:
                raise ParseFailure("archive_limit")
            names = set()
            for item in members:
                name = item.filename
                member = PurePosixPath(name)
                if (
                    name in names or member.is_absolute() or ".." in member.parts or "\\" in name or ":" in name
                    or item.flag_bits & 1 or (item.external_attr >> 16) & 0o170000 == 0o120000
                ):
                    raise ParseFailure("unsafe_archive")
                if item.file_size > max(64 * 1024, item.compress_size * 200):
                    raise ParseFailure("archive_limit")
                names.add(name)
            if not {"[Content_Types].xml", "word/document.xml"} <= names:
                raise ParseFailure("invalid_docx")
            content_types = fromstring(archive.read("[Content_Types].xml"), forbid_dtd=True)
            if not any(
                element.get("PartName") == "/word/document.xml" and element.get("ContentType") == DOCX_TYPE
                for element in content_types
            ) or any(name.lower().endswith("vbaproject.bin") for name in names):
                raise ParseFailure("invalid_docx")
            root = fromstring(archive.read("word/document.xml"), forbid_dtd=True)
        body = root.find(WORD + "body")
        if body is None:
            raise ParseFailure("invalid_docx")
        heading = ""
        for number, paragraph in enumerate(body.iter(WORD + "p"), 1):
            text = "".join(element.text or "" for element in paragraph.iter(WORD + "t"))
            style = paragraph.find(f"{WORD}pPr/{WORD}pStyle")
            if style is not None and style.get(WORD + "val", "").lower().startswith("heading"):
                heading = text[:300]
            yield Block(text, {"paragraph": number, "heading": heading})


def has_images(resources, depth: int = 0) -> bool:
    if not resources or depth >= 4:
        return False
    objects = resources.get_object().get("/XObject")
    if objects is None:
        return False
    return any(
        obj.get("/Subtype") == "/Image" or has_images(obj.get("/Resources"), depth + 1)
        for ref in list(objects.get_object().values())[:256]
        if hasattr(obj := ref.get_object(), "get")
    )


class PdfParser:
    def extract(self, path: Path) -> Iterable[Block]:
        with path.open("rb") as stream, apply_configuration(maximum_declared_stream_length=8_000_000):
            reader = PdfReader(stream, root_object_recovery_limit=1000)
            if reader.is_encrypted:
                raise ParseFailure("encrypted_pdf")
            if len(reader.pages) > 300:
                raise ParseFailure("extraction_limit")
            has_text = images = False
            for number, page in enumerate(reader.pages, 1):
                text = page.extract_text() or ""
                if text.strip():
                    has_text = True
                    for index, (_, part) in enumerate(paragraphs(text), 1):
                        yield Block(part, {"page": number, "paragraph": index})
                else:
                    images |= has_images(page.get("/Resources"))
            if not has_text and images:
                raise ParseFailure("ocr_required")


PARSERS: dict[str, Parser] = {
    "pdf": PdfParser(), "docx": DocxParser(), "txt": TxtParser(), "csv": CsvParser(), "md": MarkdownParser(),
}


def extract(path: Path, document_format: str) -> Iterable[Block]:
    total = 0
    for number, block in enumerate(PARSERS[document_format].extract(path), 1):
        total += len(block.text)
        if total > EXTRACTED_LIMIT or number > BLOCK_LIMIT:
            raise ParseFailure("extraction_limit")
        yield block
