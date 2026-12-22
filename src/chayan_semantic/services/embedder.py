from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime
from huggingface_hub import snapshot_download
from tokenizers import Tokenizer

from chayan_semantic.modules.embedding import Vectors

MODEL_REPO = "Xenova/multilingual-e5-small"
MODEL_REVISION = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
MODEL_FILE = "onnx/model_quantized.onnx"
TOKENIZER_FILE = "tokenizer.json"
MAX_TOKENS = 256
BATCH_SIZE = 16
QUERY_CACHE_SIZE = 4096


class E5Embedder:
    """multilingual-e5-small on CPU. Returned vectors have unit length, so a dot product is the cosine."""

    model_id = f"{MODEL_REPO}@{MODEL_REVISION}:{MODEL_FILE}:{MAX_TOKENS}"

    def __init__(self, model_dir: Path) -> None:
        files = download_model(model_dir)
        self._tokenizer = Tokenizer.from_file(str(files / TOKENIZER_FILE))
        self._tokenizer.enable_truncation(MAX_TOKENS)
        self._tokenizer.enable_padding(pad_id=1, pad_token="<pad>")  # noqa: S106
        self._session = onnxruntime.InferenceSession(
            str(files / MODEL_FILE), providers=["CPUExecutionProvider"]
        )
        self._input_names = {node.name for node in self._session.get_inputs()}
        self.embed_query = lru_cache(maxsize=QUERY_CACHE_SIZE)(self._embed_query)

    def embed_passages(self, texts: Sequence[str]) -> Vectors:
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        shortest_first = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        batches = [
            self._embed([f"passage: {texts[i]}" for i in shortest_first[start : start + BATCH_SIZE]])
            for start in range(0, len(texts), BATCH_SIZE)
        ]
        embedded = np.concatenate(batches)
        in_original_order = np.empty_like(embedded)
        in_original_order[shortest_first] = embedded
        return in_original_order

    def _embed_query(self, query: str) -> Vectors:
        return self._embed([f"query: {query}"])[0]

    def _embed(self, texts: Sequence[str]) -> Vectors:
        encodings = self._tokenizer.encode_batch(list(texts))
        token_ids = np.array([e.ids for e in encodings], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)
        inputs = {
            "input_ids": token_ids,
            "attention_mask": mask,
            "token_type_ids": np.zeros_like(token_ids),
        }
        hidden = self._session.run(None, {k: v for k, v in inputs.items() if k in self._input_names})[0]
        weights = mask[..., None]
        means = (hidden * weights).sum(axis=1) / weights.sum(axis=1)
        return (means / np.linalg.norm(means, axis=1, keepdims=True)).astype(np.float32)


def download_model(model_dir: Path) -> Path:
    if (model_dir / MODEL_FILE).exists() and (model_dir / TOKENIZER_FILE).exists():
        return model_dir
    snapshot_download(
        MODEL_REPO,
        revision=MODEL_REVISION,
        allow_patterns=[MODEL_FILE, TOKENIZER_FILE],
        local_dir=model_dir,
    )
    return model_dir
