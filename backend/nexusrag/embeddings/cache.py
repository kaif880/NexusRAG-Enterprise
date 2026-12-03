"""Download the pinned, data-only model snapshot into the workspace cache."""

import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from nexusrag.config.settings import Settings
from nexusrag.embeddings.profile import MODEL_ID, MODEL_REVISION

ASSETS = {
    "onnx/model.onnx": (90_405_214, "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452"),
    "tokenizer.json": (466_247, "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"),
}


def model_directory(settings: Settings) -> Path:
    return settings.embedding_cache_dir.resolve() / MODEL_REVISION


def cached(directory: Path) -> bool:
    try:
        return all((directory / name).stat().st_size == size for name, (size, _) in ASSETS.items())
    except OSError:
        return False


def verified_asset(path: Path, digest: str) -> bool:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def verified_cache(directory: Path) -> bool:
    return cached(directory) and all(verified_asset(directory / name, digest) for name, (_, digest) in ASSETS.items())


def download(directory: Path) -> None:
    for name, (size, digest) in ASSETS.items():
        path = directory / name
        if path.is_file() and path.stat().st_size == size and verified_asset(path, digest):
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{MODEL_ID}/resolve/{MODEL_REVISION}/{name}"
        temporary = None
        try:
            with urlopen(url, timeout=45) as response, NamedTemporaryFile(dir=path.parent, delete=False) as target:
                temporary = Path(target.name)
                written = 0
                while block := response.read(1024 * 1024):
                    written += len(block)
                    if written > size:
                        raise ValueError("Model download size mismatch.")
                    target.write(block)
            if written != size or not verified_asset(temporary, digest):
                raise ValueError("Model download integrity check failed.")
            temporary.replace(path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


def main() -> int:
    try:
        directory = model_directory(Settings())
        download(directory)
    except (OSError, ValueError):
        print("Could not prepare the pinned embedding model. Check network access, disk space, and cache permissions.")
        return 1
    print(f"Pinned embedding model assets cached under {directory}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
