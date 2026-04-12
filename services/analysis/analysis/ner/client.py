"""
NER-клиент на базе ONNX Runtime с автовыбором провайдера.

Порядок приоритета:
    1. CUDAExecutionProvider       — Linux + NVIDIA GPU
    2. CoreMLExecutionProvider     — Mac Apple Silicon (Neural Engine / GPU)
    3. CPUExecutionProvider        — всё остальное (fallback)

Модель: DeepPavlov/rubert-base-cased-ner (ONNX)
Маппинг меток загружается из labels.json рядом с model.onnx (создаётся export.py).
"""
from __future__ import annotations

import asyncio
import json
import platform
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort
from transformers import AutoTokenizer

from shared.logging import get_logger

logger = get_logger(__name__)

_TOKENIZER_NAME = "Davlan/bert-base-multilingual-cased-ner-hrl"
_MAX_LEN = 128

_PROVIDER_PRIORITY = [
    "CUDAExecutionProvider",
    "CoreMLExecutionProvider",
    "CPUExecutionProvider",
]


def _select_providers() -> list[str | tuple]:
    """Выбирает лучший доступный провайдер + CPU как fallback."""
    available = set(ort.get_available_providers())

    for preferred in _PROVIDER_PRIORITY:
        if preferred in available:
            providers: list[str | tuple] = [preferred]
            if preferred != "CPUExecutionProvider":
                providers.append("CPUExecutionProvider")
            logger.info(
                "ner_provider_selected",
                provider=preferred,
                platform=platform.system(),
                machine=platform.machine(),
            )
            return providers

    return ["CPUExecutionProvider"]


def _load_entity_label_ids(labels_path: Path) -> tuple[set[int], set[int]]:
    """Читает labels.json и возвращает (b_entity_ids, i_entity_ids).

    Используем только B-ORG / I-ORG: принятие B-LOC давало слишком много
    ложных срабатываний на географические названия (страны, регионы, города),
    которые в реальных новостях часто встречаются в контексте упоминания компаний.
    """
    with open(labels_path, encoding="utf-8") as f:
        id2label: dict[str, str] = json.load(f)
    b_ids = {
        int(k) for k, v in id2label.items()
        if v.startswith("B-ORG")
    }
    i_ids = {
        int(k) for k, v in id2label.items()
        if v.startswith("I-ORG")
    }
    return b_ids, i_ids


_MIN_ENTITY_LEN = 3   # минимальная длина сущности в символах

_STOPLIST: set[str] = {
    "МОСКВА", "ОСКВА", "ОСКВ", "РФ", "России", "России.", "Россия",
    "РИА Новости", "РИА", "Интерфакс", "ТАСС",
    "Москва", "москва",
}


def _extract_orgs(
    tokens: list[str],
    label_ids: list[int],
    b_entity: set[int],
    i_entity: set[int],
) -> list[str]:
    """Собирает ORG-сущности в строки с дедупликацией."""
    orgs: list[str] = []
    current: list[str] = []

    for tok, lid in zip(tokens, label_ids):
        if tok in ("[CLS]", "[SEP]", "[PAD]"):
            if current:
                orgs.append("".join(current))
                current = []
            continue

        if lid in b_entity:
            if current:
                orgs.append("".join(current))
            current = [tok.lstrip("#")]
        elif lid in i_entity and current:
            current.append(tok[2:] if tok.startswith("##") else " " + tok)
        else:
            if current:
                orgs.append("".join(current))
                current = []

    if current:
        orgs.append("".join(current))

    seen: set[str] = set()
    result: list[str] = []
    for org in orgs:
        org = org.strip()
        if not org or len(org) < _MIN_ENTITY_LEN:
            continue
        if org in _STOPLIST:
            continue
        if org not in seen:
            seen.add(org)
            result.append(org)
    return result


class NerClient:
    """
    Async-safe NER-клиент на основе ONNX Runtime.

    Синхронный инференс выполняется в ThreadPoolExecutor,
    чтобы не блокировать asyncio event loop.

    Использование:
        client = NerClient(model_path="/models/ner_model/1/model.onnx")
        await client.setup()

        results = await client.predict_batch(["Газпром отчитался", "Лукойл растёт"])
        # [["Газпром"], ["Лукойл"]]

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
            thread_name_prefix="ner",
        )
        self._inter_op_threads = inter_op_threads
        self._intra_op_threads = intra_op_threads
        self._tokenizer: Any = None
        self._session: ort.InferenceSession | None = None
        self._b_entity: set[int] = set()
        self._i_entity: set[int] = set()

    async def setup(self) -> None:
        """Загружает токенизатор и инициализирует ONNX Runtime сессию.
        Вызывать один раз при старте приложения (в lifespan).
        """
        loop = asyncio.get_running_loop()

        def _load() -> tuple:
            tokenizer = AutoTokenizer.from_pretrained(_TOKENIZER_NAME)

            sess_opts = ort.SessionOptions()
            sess_opts.inter_op_num_threads = self._inter_op_threads
            sess_opts.intra_op_num_threads = self._intra_op_threads
            sess_opts.graph_optimization_level = (
                ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            )

            providers = _select_providers()
            session = ort.InferenceSession(
                self._model_path,
                sess_options=sess_opts,
                providers=providers,
            )

            labels_path = Path(self._model_path).parent / "labels.json"
            b_entity, i_entity = _load_entity_label_ids(labels_path)
            return tokenizer, session, b_entity, i_entity

        logger.info("ner_client_loading", model_path=self._model_path)
        self._tokenizer, self._session, self._b_entity, self._i_entity = (
            await loop.run_in_executor(self._executor, _load)
        )
        logger.info(
            "ner_client_ready",
            model_path=self._model_path,
            b_org_ids=sorted(self._b_entity),
            i_org_ids=sorted(self._i_entity),
        )

    async def close(self) -> None:
        self._executor.shutdown(wait=False)
        logger.info("ner_client_closed")

    async def predict_batch(self, texts: list[str]) -> list[list[str]]:
        """
        Запускает NER на батче текстов.
        Возвращает список найденных организаций для каждого текста.
        Использует sliding window для текстов длиннее max_len.
        """
        if not texts:
            return []
        if self._session is None or self._tokenizer is None:
            raise RuntimeError("NerClient.setup() was not called")

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self._executor, self._predict_sync, texts
        )

    # ── private ──────────────────────────────────────────────────────────

    _WINDOW_OVERLAP = 32  # перекрытие окон в токенах

    def _predict_sync(self, texts: list[str]) -> list[list[str]]:
        results: list[list[str]] = []
        for text in texts:
            orgs = self._predict_single_sliding(text)
            results.append(orgs)
        return results

    def _predict_single_sliding(self, text: str) -> list[str]:
        """NER с sliding window: если текст длиннее max_len, разбиваем на окна."""
        enc_full = self._tokenizer(
            text,
            return_tensors="np",
            padding=False,
            truncation=False,
            add_special_tokens=False,
        )
        input_ids_full = enc_full["input_ids"][0]  # (seq_len,)
        total_tokens = len(input_ids_full)

        # Реальная ёмкость окна (минус [CLS] и [SEP])
        window_capacity = self._max_len - 2
        stride = max(window_capacity - self._WINDOW_OVERLAP, 1)

        all_orgs: list[str] = []

        if total_tokens <= window_capacity:
            # Текст помещается в одно окно — стандартный путь
            return self._predict_window(text)

        # Sliding window
        for start in range(0, total_tokens, stride):
            chunk_ids = input_ids_full[start: start + window_capacity]
            chunk_text = self._tokenizer.decode(chunk_ids, skip_special_tokens=True)
            orgs = self._predict_window(chunk_text)
            all_orgs.extend(orgs)

            if start + window_capacity >= total_tokens:
                break

        # Дедупликация с сохранением порядка
        seen: set[str] = set()
        unique: list[str] = []
        for org in all_orgs:
            if org not in seen:
                seen.add(org)
                unique.append(org)
        return unique

    def _predict_window(self, text: str) -> list[str]:
        """Предсказание для одного окна текста (≤ max_len токенов)."""
        enc = self._tokenizer(
            [text],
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

        logits = outputs[0]                   # (1, seq, 9)
        label_ids = logits.argmax(axis=-1)    # (1, seq)

        tokens = self._tokenizer.convert_ids_to_tokens(enc["input_ids"][0])
        return _extract_orgs(
            tokens, label_ids[0].tolist(), self._b_entity, self._i_entity
        )
