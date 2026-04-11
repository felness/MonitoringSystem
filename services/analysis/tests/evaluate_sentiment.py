"""
Оценка качества Sentiment-модели на аннотированном датасете.

Запуск из директории services/analysis:
    python -m tests.evaluate_sentiment
"""
from __future__ import annotations

import asyncio
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from analysis.sentiment.client import SentimentClient

GOLD_PATH  = Path(__file__).parent / "data" / "sentiment_gold.json"
MODEL_PATH = ROOT / "analysis/models/sentiment_model/1/model.onnx"

LABELS = ["positive", "neutral", "negative"]


# ── Матрица ошибок ──────────────────────────────────────────────────────────

def _empty_matrix() -> dict[str, dict[str, int]]:
    return {true: {pred: 0 for pred in LABELS} for true in LABELS}


def _prf_per_class(matrix: dict[str, dict[str, int]]) -> dict[str, dict[str, float]]:
    """Вычисляет precision / recall / F1 для каждого класса (one-vs-rest)."""
    result: dict[str, dict[str, float]] = {}
    for cls in LABELS:
        tp = matrix[cls][cls]
        fp = sum(matrix[other][cls] for other in LABELS if other != cls)
        fn = sum(matrix[cls][other] for other in LABELS if other != cls)
        p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        r = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
        result[cls] = {"precision": p, "recall": r, "f1": f,
                       "tp": tp, "fp": fp, "fn": fn}
    return result


def _macro_avg(per_class: dict[str, dict[str, float]]) -> dict[str, float]:
    n = len(per_class)
    return {
        "precision": sum(v["precision"] for v in per_class.values()) / n,
        "recall":    sum(v["recall"]    for v in per_class.values()) / n,
        "f1":        sum(v["f1"]        for v in per_class.values()) / n,
    }


def _accuracy(matrix: dict[str, dict[str, int]]) -> float:
    correct = sum(matrix[c][c] for c in LABELS)
    total   = sum(matrix[r][c] for r in LABELS for c in LABELS)
    return correct / total if total > 0 else 0.0


# ── Вывод ───────────────────────────────────────────────────────────────────

def _print_confusion_matrix(matrix: dict[str, dict[str, int]]) -> None:
    print("\n  Confusion matrix (строки = gold, столбцы = predicted):")
    header = f"  {'':>12}" + "".join(f"  {p:>10}" for p in LABELS)
    print(header)
    print(f"  {'─' * (12 + 12 * len(LABELS))}")
    for true_lbl in LABELS:
        row = f"  {true_lbl:>12}"
        for pred_lbl in LABELS:
            row += f"  {matrix[true_lbl][pred_lbl]:>10}"
        print(row)


def _print_per_class(per_class: dict[str, dict[str, float]]) -> None:
    print("\n  Метрики по классам:")
    print(f"  {'Класс':>12}  {'Precision':>10}  {'Recall':>8}  {'F1':>8}  "
          f"{'TP':>5}  {'FP':>5}  {'FN':>5}")
    print(f"  {'─' * 64}")
    for cls in LABELS:
        m = per_class[cls]
        print(f"  {cls:>12}  {m['precision']:>10.4f}  {m['recall']:>8.4f}  "
              f"{m['f1']:>8.4f}  {m['tp']:>5}  {m['fp']:>5}  {m['fn']:>5}")


# ── Основная функция ─────────────────────────────────────────────────────────

async def evaluate() -> None:
    gold = json.loads(GOLD_PATH.read_text(encoding="utf-8"))

    client = SentimentClient(model_path=MODEL_PATH)
    await client.setup()

    # Aspect-based: каждая запись — конкретный текст + компания.
    # Модель получает подготовленный текст. Компания уже выделена в gold.
    texts = [item["text"] for item in gold]
    results = await client.predict_batch(texts)
    await client.close()

    matrix = _empty_matrix()
    errors: list[tuple] = []

    for item, res in zip(gold, results):
        true_lbl = item["label"]
        pred_lbl = res.label
        matrix[true_lbl][pred_lbl] += 1
        if true_lbl != pred_lbl:
            errors.append((item["id"], item["company"], true_lbl, pred_lbl, round(res.score, 3)))

    per_class = _prf_per_class(matrix)
    macro     = _macro_avg(per_class)
    acc       = _accuracy(matrix)

    print(f"\n{'═' * 70}")
    print(f"  Sentiment Evaluation — seara/rubert-tiny2-russian-sentiment")
    print(f"{'═' * 70}")
    print(f"  Примеров:   {len(gold)}")
    print(f"  Accuracy:   {acc:.4f}  ({sum(matrix[c][c] for c in LABELS)}/{len(gold)} верных)")

    _print_confusion_matrix(matrix)
    _print_per_class(per_class)

    print(f"\n  Macro-average:")
    print(f"  Precision: {macro['precision']:.4f}   "
          f"Recall: {macro['recall']:.4f}   "
          f"F1: {macro['f1']:.4f}")

    if errors:
        print(f"\n  Ошибки классификации ({len(errors)}):")
        print(f"  {'ID':>4}  {'Компания':<22}  {'Gold':>8}  {'Pred':>8}  {'Conf':>6}")
        print(f"  {'─' * 55}")
        for eid, company, true_lbl, pred_lbl, conf in errors:
            print(f"  {eid:>4}  {company:<22}  {true_lbl:>8}  {pred_lbl:>8}  {conf:>6.3f}")
    else:
        print("\n  Нет ошибок классификации!")

    print(f"\n{'═' * 70}\n")


if __name__ == "__main__":
    asyncio.run(evaluate())
