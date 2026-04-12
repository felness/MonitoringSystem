"""
Экспорт sentiment-модели → ONNX.

Запускать один раз локально перед деплоем:
    python analysis/sentiment/export.py

Модель: seara/rubert-tiny2-russian-sentiment
  — лёгкая (~112 MB), обучена на русских текстах
  — 3 класса: NEGATIVE / NEUTRAL / POSITIVE

Результат: analysis/models/sentiment_model/1/model.onnx
           analysis/models/sentiment_model/1/labels.json
"""
from __future__ import annotations

import json
import platform
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

MODEL_NAME = "seara/rubert-tiny2-russian-sentiment"
OUT_PATH = Path(__file__).parent.parent / "models" / "sentiment_model" / "1" / "model.onnx"
MAX_LEN = 512


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    print(f"Loading model: {MODEL_NAME}")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME)
    model.eval()
    model = model.to("cpu")

    dummy = tokenizer(
        "Газпром отчитался об убытках за квартал",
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
                "logits":         {0: "batch"},
            },
            opset_version=17,
            do_constant_folding=True,
        )

    labels_path = OUT_PATH.parent / "labels.json"
    with open(labels_path, "w", encoding="utf-8") as f:
        json.dump(model.config.id2label, f, ensure_ascii=False, indent=2)

    print(f"✓ Labels: {model.config.id2label}")
    print(f"✓ Exported: {OUT_PATH} ({OUT_PATH.stat().st_size / 1_048_576:.1f} MB)")
    print()
    print("Теперь укажи путь в .env: SENTIMENT_MODEL_PATH=/models/sentiment_model/1/model.onnx")


if __name__ == "__main__":
    main()
