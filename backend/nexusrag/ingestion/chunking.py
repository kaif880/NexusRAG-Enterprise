import re
import unicodedata
from bisect import bisect_right
from dataclasses import dataclass
from itertools import groupby
from typing import Iterable

from nexusrag.ingestion.parsers import Block, ParseFailure


@dataclass(frozen=True)
class Chunk:
    text: str
    source: dict


def normalize(value: str) -> str:
    text = unicodedata.normalize("NFC", value)
    text = "".join(
        char if char in "\n\t" or unicodedata.category(char) not in {"Cc", "Cs"} else " "
        for char in text.replace("\r\n", "\n").replace("\r", "\n")
    )
    return "\n".join(re.sub(r"[^\S\n]+", " ", line).strip() for line in text.split("\n")).strip()


def anchor(block: Block) -> tuple:
    return block.source.get("page"), block.source.get("heading")


def partition(blocks: Iterable[Block], size: int, overlap: int) -> Iterable[Chunk]:
    if size < 1 or not 0 <= overlap <= size // 2:
        raise ValueError("Invalid chunk bounds.")
    emitted = False
    for _, group in groupby(blocks, key=anchor):
        parts, sources, starts, ends = [], [], [], []
        offset = 0
        for block in group:
            text = normalize(block.text)
            if not text:
                continue
            starts.append(offset)
            ends.append(offset + len(text))
            parts.append(text)
            sources.append(block.source)
            offset += len(text) + 2
        section = "\n\n".join(parts)
        start = 0
        while start < len(section):
            end = min(start + size, len(section))
            if end < len(section):
                lower = start + size * 2 // 3
                preferred = section.rfind("\n\n", lower, end + 1)
                if preferred < 0:
                    preferred = section.rfind(" ", lower, end + 1)
                if preferred > start:
                    end = preferred
            text = section[start:end].strip()
            if text:
                first = bisect_right(ends, start)
                last = bisect_right(starts, end - 1)
                emitted = True
                yield Chunk(text, {"locations": sources[first:last], "start": start, "end": end})
            if end == len(section):
                break
            start = max(start + 1, end - overlap)
    if not emitted:
        raise ParseFailure("empty_document")
