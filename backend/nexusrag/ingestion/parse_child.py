import json
import sys
from dataclasses import asdict
from pathlib import Path

from nexusrag.ingestion.sandbox import limit_memory


def parse(path: Path, file_format: str, size: int, overlap: int) -> dict:
    try:
        limit_memory()
    except (OSError, ValueError):
        return {"error": "parser_unavailable"}

    from nexusrag.ingestion.chunking import normalize, partition
    from nexusrag.ingestion.parsers import ParseFailure, extract

    try:
        blocks = list(extract(path, file_format))
        preview = "\n\n".join(text for block in blocks if (text := normalize(block.text)))
        return {
            "chunks": [asdict(chunk) for chunk in partition(blocks, size, overlap)],
            "preview": preview[:60000], "truncated": len(preview) > 60000,
        }
    except ParseFailure as failure:
        return {"error": failure.code}
    except MemoryError:
        return {"error": "extraction_limit"}
    except Exception:
        return {"error": "corrupt_document"}


if __name__ == "__main__":
    path, file_format, size, overlap = sys.argv[1:]
    result = parse(Path(path), file_format, int(size), int(overlap))
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode())
