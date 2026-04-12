"""
Sentiment-клиент на базе ONNX Runtime.

Модель: seara/rubert-tiny2-russian-sentiment
Классы: NEGATIVE / NEUTRAL / POSITIVE

Экспорт: python analysis/sentiment/export.py
"""
from __future__ import annotations

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort
from transformers import AutoTokenizer

from shared.logging import get_logger

logger = get_logger(__name__)

_TOKENIZER_NAME = "seara/rubert-tiny2-russian-sentiment"
_MAX_LEN = 512

_LABEL_MAP = {
    "NEGATIVE": "negative",
    "NEUTRAL":  "neutral",
    "POSITIVE": "positive",
    # fallback если id2label хранит строки с нижним регистром
    "negative": "negative",
    "neutral":  "neutral",
    "positive": "positive",
}


def _softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - x.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


class SentimentResult:
    __slots__ = ("label", "score")

    def __init__(self, label: str, score: float) -> None:
        self.label = label    # 'negative' | 'neutral' | 'positive'
        self.score = score    # вероятность предсказанного класса 0..1

    def __repr__(self) -> str:
        return f"SentimentResult(label={self.label!r}, score={self.score:.3f})"


class SentimentClient:
    """
    Async-safe sentiment-клиент.

    Использование:
        client = SentimentClient(model_path="...")
        await client.setup()
        results = await client.predict_batch(["текст1", "текст2"])
        # [SentimentResult(label='negative', score=0.92), ...]
        await client.close()
    """

    def __init__(
        self,
        model_path: str | Path,
        max_len: int = _MAX_LEN,
        executor_workers: int = 2,
        inter_op_threads: int = 1,
        intra_op_threads: int = 4,
    ) -> None:
        self._model_path = str(model_path)
        self._max_len = max_len
        self._executor = ThreadPoolExecutor(
            max_workers=executor_workers,
            thread_name_prefix="sentiment",
        )
        self._inter_op_threads = inter_op_threads
        self._intra_op_threads = intra_op_threads
        self._tokenizer: Any = None
        self._session: ort.InferenceSession | None = None
        self._id2label: dict[int, str] = {}

    async def setup(self) -> None:
        loop = asyncio.get_running_loop()

        def _load() -> tuple:
            tokenizer = AutoTokenizer.from_pretrained(_TOKENIZER_NAME)

            sess_opts = ort.SessionOptions()
            sess_opts.inter_op_num_threads = self._inter_op_threads
            sess_opts.intra_op_num_threads = self._intra_op_threads
            sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

            available = set(ort.get_available_providers())
            providers: list[str | tuple] = []
            for p in ("CUDAExecutionProvider", "CoreMLExecutionProvider", "CPUExecutionProvider"):
                if p in available:
                    providers = [p]
                    if p != "CPUExecutionProvider":
                        providers.append("CPUExecutionProvider")
                    break

            session = ort.InferenceSession(
                self._model_path,
                sess_options=sess_opts,
                providers=providers or ["CPUExecutionProvider"],
            )

            labels_path = Path(self._model_path).parent / "labels.json"
            with open(labels_path, encoding="utf-8") as f:
                raw = json.load(f)
            id2label = {int(k): v for k, v in raw.items()}
            return tokenizer, session, id2label

        logger.info("sentiment_client_loading", model_path=self._model_path)
        self._tokenizer, self._session, self._id2label = (
            await loop.run_in_executor(self._executor, _load)
        )
        logger.info("sentiment_client_ready", labels=self._id2label)

    async def close(self) -> None:
        self._executor.shutdown(wait=False)
        logger.info("sentiment_client_closed")

    async def predict_batch(self, texts: list[str]) -> list[SentimentResult]:
        if not texts:
            return []
        if self._session is None or self._tokenizer is None:
            raise RuntimeError("SentimentClient.setup() was not called")
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor, self._predict_sync, texts)

    def _predict_sync(self, texts: list[str]) -> list[SentimentResult]:
        enc = self._tokenizer(
            texts,
            return_tensors="np",
            padding="max_length",
            max_length=self._max_len,
            truncation=True,
        )
        outputs = self._session.run(
            output_names=["logits"],
            input_feed={
                "input_ids":      enc["input_ids"].astype(np.int64),
                "attention_mask": enc["attention_mask"].astype(np.int64),
            },
        )
        logits = outputs[0]           # (batch, 3)
        probs = _softmax(logits)      # (batch, 3)
        pred_ids = probs.argmax(axis=-1)  # (batch,)

        results: list[SentimentResult] = []
        for i, pred_id in enumerate(pred_ids):
            raw_label = self._id2label.get(int(pred_id), "neutral")
            label = _LABEL_MAP.get(raw_label, "neutral")
            score = float(probs[i, pred_id])
            results.append(SentimentResult(label=label, score=score))
        return results
