"""
Экспорт BERT NER → ONNX.

Запускать один раз локально перед деплоем:
    python analysis/ner/export.py

Поддерживаемые устройства для экспорта:
    - Mac Apple Silicon (mps)
    - Linux + NVIDIA (cuda)
    - Всё остальное (cpu)

Результат: analysis/models/ner_model/1/model.onnx
"""
from __future__ import annotations

import platform
from pathlib import Path

import torch
from transformers import AutoModelForTokenClassification, AutoTokenizer

MODEL_NAME = "Davlan/bert-base-multilingual-cased-ner-hrl"
OUT_PATH = Path(__file__).parent.parent / "models" / "ner_model" / "1" / "model.onnx"
MAX_LEN = 128


def _get_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    if platform.system() == "Darwin" and torch.backends.mps.is_available():
        # MPS используем только для загрузки и проверки,
        # но ONNX export требует CPU — torch.onnx не поддерживает MPS
        return torch.device("cpu")
    return torch.device("cpu")


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    print(f"Loading model: {MODEL_NAME}")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    # ONNX export всегда на CPU — провайдер (CUDA/CoreML) выбирается в рантайме
    model = AutoModelForTokenClassification.from_pretrained(MODEL_NAME)
    model.eval()
    model = model.to("cpu")

    dummy = tokenizer(
        "Газпром отчитался за квартал",
        return_tensors="pt",
        padding="max_length",
        max_length=MAX_LEN,
        truncation=True,
    )
    dummy_input = (
        dummy["input_ids"].to("cpu"),
        dummy["attention_mask"].to("cpu"),
    )

    print(f"Exporting to ONNX: {OUT_PATH}")
    with torch.no_grad():
        torch.onnx.export(
            model,
            dummy_input,
            str(OUT_PATH),
            input_names=["input_ids", "attention_mask"],
            output_names=["logits"],
            dynamic_axes={
                "input_ids":      {0: "batch", 1: "seq"},
                "attention_mask": {0: "batch", 1: "seq"},
                "logits":         {0: "batch", 1: "seq"},
            },
            opset_version=17,
            do_constant_folding=True,
        )

    import json
    labels_path = OUT_PATH.parent / "labels.json"
    with open(labels_path, "w", encoding="utf-8") as f:
        json.dump(model.config.id2label, f, ensure_ascii=False, indent=2)
    print(f"✓ Labels saved: {labels_path}")
    print(f"  {model.config.id2label}")

    print(f"✓ Exported: {OUT_PATH} ({OUT_PATH.stat().st_size / 1_048_576:.1f} MB)")
    print()


if __name__ == "__main__":
    main()
