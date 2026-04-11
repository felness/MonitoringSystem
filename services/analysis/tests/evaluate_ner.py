"""
Оценка качества NER-модели на аннотированном датасете.

Запуск из директории services/analysis:
    python -m tests.evaluate_ner
    python -m tests.evaluate_ner --no-sliding   # сравнение: truncation vs sliding window
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from analysis.ner.client import NerClient

GOLD_PATH = Path(__file__).parent / "data" / "ner_gold.json"
MODEL_PATH = ROOT / "analysis/models/ner_model/1/model.onnx"

STOPLIST = {"МОСКВА", "ОСКВА", "РФ", "России", "Россия", "РИА Новости", "РИА", "Интерфакс", "ТАСС", "Москва"}


def normalize(name: str) -> str:
    """Упрощённая нормализация для сравнения: нижний регистр, без окончаний.

    Схлопывает пробелы вокруг дефиса: 'Альфа - Банк' → 'альфа-банк',
    чтобы совпадало с 'Альфа-Банк'.
    """
    s = name.lower().strip()
    # убираем пробелы вокруг дефиса: " - " → "-"
    import re as _re
    s = _re.sub(r"\s*-\s*", "-", s)
    return s.rstrip("аяеёийоуыьэюяaeiou")


def entities_match(predicted: list[str], expected: list[str]) -> tuple[int, int, int]:
    """Возвращает (tp, fp, fn) для одного примера."""
    pred_norm = {normalize(e) for e in predicted if e not in STOPLIST}
    gold_norm = {normalize(e) for e in expected}

    tp = len(pred_norm & gold_norm)
    fp = len(pred_norm - gold_norm)
    fn = len(gold_norm - pred_norm)
    return tp, fp, fn


def prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall    = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1        = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
    return precision, recall, f1


def print_table(header: str, rows: list[tuple]) -> None:
    print(f"\n{'─' * 60}")
    print(f"  {header}")
    print(f"{'─' * 60}")
    for row in rows:
        print("  " + "  ".join(str(c) for c in row))
    print(f"{'─' * 60}\n")


async def evaluate(use_sliding: bool = True) -> dict:
    gold = json.loads(GOLD_PATH.read_text(encoding="utf-8"))

    client = NerClient(model_path=MODEL_PATH)
    await client.setup()

    # Если тестируем без sliding window — monkey-patch predict_sync:
    # вместо _predict_single_sliding (с window-логикой) вызываем _predict_window напрямую,
    # что даёт классический truncation на max_len токенов.
    if not use_sliding:
        client._predict_sync = lambda texts: [client._predict_window(t) for t in texts]

    texts = [item["text"] for item in gold]
    predictions = await client.predict_batch(texts)
    await client.close()

    total_tp = total_fp = total_fn = 0
    per_example = []

    long_text_tp = long_text_fp = long_text_fn = 0  # отдельно для длинных текстов

    for item, pred in zip(gold, predictions):
        expected = item["entities"]
        tp, fp, fn = entities_match(pred, expected)
        total_tp += tp
        total_fp += fp
        total_fn += fn

        # Длинные тексты (с комментарием sliding window)
        if item.get("comment") and "sliding" in item.get("comment", ""):
            long_text_tp += tp
            long_text_fp += fp
            long_text_fn += fn

        p, r, f = prf(tp, fp, fn)
        status = "✓" if fn == 0 and fp == 0 else ("△" if fn > 0 or fp > 0 else "✗")
        per_example.append((
            f"#{item['id']:2d}",
            status,
            f"gold={expected}",
            f"pred={pred}",
            f"tp={tp} fp={fp} fn={fn}",
        ))

    precision, recall, f1 = prf(total_tp, total_fp, total_fn)

    mode = "Sliding Window" if use_sliding else "Truncation (128 tokens)"
    print(f"\n{'═' * 60}")
    print(f"  NER Evaluation — {mode}")
    print(f"{'═' * 60}")
    print(f"  Примеров:   {len(gold)}")
    print(f"  TP: {total_tp}  FP: {total_fp}  FN: {total_fn}")
    print(f"  Precision:  {precision:.4f}")
    print(f"  Recall:     {recall:.4f}")
    print(f"  F1:         {f1:.4f}")

    if long_text_tp + long_text_fp + long_text_fn > 0:
        lp, lr, lf = prf(long_text_tp, long_text_fp, long_text_fn)
        print(f"\n  Длинные тексты (>128 токенов):")
        print(f"  Precision: {lp:.4f}  Recall: {lr:.4f}  F1: {lf:.4f}")
    print(f"{'═' * 60}\n")

    print("  Детализация по примерам:")
    for row in per_example:
        print(f"  {row[0]} {row[1]}  {row[4]}")
        print(f"       {row[2]}")
        print(f"       {row[3]}")

    return {"precision": precision, "recall": recall, "f1": f1, "mode": mode}


async def compare_modes() -> None:
    """Сравнение truncation vs sliding window на длинных текстах."""
    print("\n" + "═" * 60)
    print("  СРАВНЕНИЕ: Truncation vs Sliding Window")
    print("═" * 60)

    result_sliding = await evaluate(use_sliding=True)
    result_truncation = await evaluate(use_sliding=False)

    print("\n  Итоговое сравнение:")
    print(f"  {'Режим':<25} {'Precision':>10} {'Recall':>10} {'F1':>10}")
    print(f"  {'─' * 55}")
    for r in [result_truncation, result_sliding]:
        print(f"  {r['mode']:<25} {r['precision']:>10.4f} {r['recall']:>10.4f} {r['f1']:>10.4f}")
    delta_f1 = result_sliding["f1"] - result_truncation["f1"]
    print(f"\n  Прирост F1 от sliding window: {delta_f1:+.4f} ({delta_f1 * 100:+.1f} п.п.)")


if __name__ == "__main__":
    if "--no-sliding" in sys.argv:
        asyncio.run(compare_modes())
    else:
        asyncio.run(evaluate(use_sliding=True))
