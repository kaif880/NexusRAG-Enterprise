import unicodedata
from dataclasses import dataclass
from threading import Lock

import numpy as np

from nexusrag.config.settings import Settings
from nexusrag.embeddings.cache import cached, model_directory, verified_cache
from nexusrag.embeddings.profile import DIMENSION, TOKEN_LIMIT, TOKEN_OVERLAP


class EmbeddingFailure(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Span:
    text: str
    start: int
    end: int
    tokens: int


def normalize_query(value: str) -> str:
    query = " ".join(unicodedata.normalize("NFKC", value).split())
    if not query or len(query) > 1200 or any(unicodedata.category(char) in {"Cc", "Cs"} for char in query):
        raise EmbeddingFailure("invalid_semantic_query")
    return query


class EmbeddingModel:
    def __init__(self, settings: Settings):
        self.directory = model_directory(settings)
        self.batch_size = settings.embedding_batch_size
        self.threads = settings.embedding_threads
        self._model = None
        self._guard = Lock()
        self.load_failed = False

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def assets_present(self) -> bool:
        return cached(self.directory)

    def _load(self):
        if self._model is not None:
            return self._model
        try:
            if not verified_cache(self.directory):
                raise ValueError("Embedding assets are unavailable.")
            from onnxruntime import InferenceSession, SessionOptions
            from tokenizers import Tokenizer

            options = SessionOptions()
            options.intra_op_num_threads = self.threads
            options.inter_op_num_threads = 1
            session = InferenceSession(str(self.directory / "onnx/model.onnx"), options,
                                       providers=["CPUExecutionProvider"])
            tokenizer = Tokenizer.from_file(str(self.directory / "tokenizer.json"))
            tokenizer.no_truncation()
            tokenizer.no_padding()
            inputs = {entry.name for entry in session.get_inputs()}
            output = next(entry for entry in session.get_outputs() if entry.name == "last_hidden_state")
            if inputs != {"input_ids", "attention_mask", "token_type_ids"} or output.shape[-1] != DIMENSION:
                raise ValueError("Embedding model profile mismatch.")
            self._model = session, tokenizer
            self.load_failed = False
            return self._model
        except Exception:
            self.load_failed = True
            raise EmbeddingFailure("embedding_model_unavailable") from None

    @staticmethod
    def _count(tokenizer, text: str) -> int:
        return len(tokenizer.encode(text).ids)

    def prepare(self, text: str) -> list[Span]:
        with self._guard:
            _, tokenizer = self._load()
            offsets = tokenizer.encode(text, add_special_tokens=False).offsets
            if not offsets:
                raise EmbeddingFailure("empty_embedding_input")
            payload = TOKEN_LIMIT - tokenizer.num_special_tokens_to_add(False)
            spans = []
            first = 0
            while first < len(offsets):
                last = min(first + payload, len(offsets))
                start = offsets[first][0] if first else 0
                while last > first:
                    end = offsets[last][0] if last < len(offsets) else len(text)
                    excerpt = text[start:end]
                    count = self._count(tokenizer, excerpt)
                    if end > start and count <= TOKEN_LIMIT:
                        break
                    last -= 1
                if first == last:
                    raise EmbeddingFailure("embedding_token_limit")
                spans.append(Span(excerpt, start, end, count))
                if last == len(offsets):
                    break
                first = max(first + 1, last - TOKEN_OVERLAP)
            return spans

    def encode(self, texts: list[str]) -> list[list[float]]:
        if not texts or len(texts) > self.batch_size or any(not text.strip() for text in texts):
            raise EmbeddingFailure("invalid_embedding_input")
        if not self._guard.acquire(blocking=False):
            raise EmbeddingFailure("embedding_busy")
        try:
            session, tokenizer = self._load()
            encoded = tokenizer.encode_batch(texts)
            counts = [len(item.ids) for item in encoded]
            if min(counts) <= tokenizer.num_special_tokens_to_add(False):
                raise EmbeddingFailure("invalid_embedding_input")
            if max(counts) > TOKEN_LIMIT:
                raise EmbeddingFailure("embedding_token_limit")
            try:
                shape = len(texts), max(counts)
                ids = np.full(shape, tokenizer.token_to_id("[PAD]"), dtype=np.int64)
                mask = np.zeros(shape, dtype=np.int64)
                types = np.zeros(shape, dtype=np.int64)
                for index, (item, count) in enumerate(zip(encoded, counts, strict=True)):
                    ids[index, :count] = item.ids
                    mask[index, :count] = item.attention_mask
                    types[index, :count] = item.type_ids
                hidden, = session.run(["last_hidden_state"], {"input_ids": ids, "attention_mask": mask, "token_type_ids": types})
                # Apply the pinned Sentence Transformers attention-masked mean pooling and L2 normalization.
                weights = mask[:, :, None].astype(np.float32)
                values = (hidden * weights).sum(axis=1) / weights.sum(axis=1)
                norms = np.linalg.norm(values, axis=1, keepdims=True)
                values = values / np.maximum(norms, 1e-12)
            except Exception:
                raise EmbeddingFailure("embedding_inference_failed") from None
            if (
                values.shape != (len(texts), DIMENSION) or not np.isfinite(values).all()
                or not np.allclose(np.linalg.norm(values, axis=1), 1, rtol=1e-5, atol=1e-5)
            ):
                raise EmbeddingFailure("invalid_embedding_vector")
            return values.tolist()
        finally:
            self._guard.release()
