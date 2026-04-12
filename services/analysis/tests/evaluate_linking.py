"""
Оценка качества Company Linking на аннотированном датасете.

Тестирует Stage 1 (fuzzy matching) без реального GigaChat-подключения.
Случаи с method="gigachat" оцениваются отдельно — ожидаемо не находятся fuzzy.

Запуск из директории services/analysis:
    python -m tests.evaluate_linking
    python -m tests.evaluate_linking --threshold 85   # ручная настройка порога
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import pymorphy3 as pymorphy2
from rapidfuzz import fuzz

GOLD_PATH = Path(__file__).parent / "data" / "linking_gold.json"

_MORPH = pymorphy2.MorphAnalyzer()

DEFAULT_THRESHOLD = 88


# ── Нормализация (копия из company_linker.py) ────────────────────────────────

def _lemmatize(text: str) -> str:
    words = re.sub(r"[^\w\s]", " ", text.lower()).split()
    return " ".join(
        _MORPH.parse(w)[0].normal_form for w in words if w
    )


def _fuzzy_match(
    entity: str,
    company_index: dict[str, int],
    threshold: int,
) -> int | None:
    lemma = _lemmatize(entity)
    best_id: int | None = None
    best_score = 0

    for name_norm, cid in company_index.items():
        score = fuzz.WRatio(lemma, name_norm)
        if score > best_score:
            best_score = score
            best_id = cid

    if best_score >= threshold:
        return best_id
    return None


def _build_index(companies: list[dict], threshold: int = DEFAULT_THRESHOLD) -> dict[str, int]:
    index: dict[str, int] = {}
    for c in companies:
        index[_lemmatize(c["name"])] = c["id"]
        for alias in c.get("aliases", []):
            index[_lemmatize(alias)] = c["id"]
    return index


# ── Оценка при фиксированном пороге ─────────────────────────────────────────

def evaluate_threshold(
    companies: list[dict],
    cases: list[dict],
    threshold: int,
    verbose: bool = True,
) -> dict:
    index = _build_index(companies, threshold)

    tp = fp = fn = tn = 0
    errors: list[tuple] = []

    for case in cases:
        entity       = case["entity"]
        expected_id  = case["expected_company_id"]  # None → "нет компании"
        method       = case["method"]

        predicted_id = _fuzzy_match(entity, index, threshold)

        if expected_id is None:
            # Ожидается: "не найдена"
            if predicted_id is None:
                tn += 1
            else:
                fp += 1
                errors.append((case["id"], entity, expected_id, predicted_id, method, "FP"))
        else:
            if predicted_id == expected_id:
                tp += 1
            elif predicted_id is None:
                fn += 1
                errors.append((case["id"], entity, expected_id, predicted_id, method, "FN"))
            else:
                fp += 1
                errors.append((case["id"], entity, expected_id, predicted_id, method, "FP/wrong"))

    total       = len(cases)
    precision   = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall      = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1          = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
    accuracy    = (tp + tn) / total if total > 0 else 0.0

    if verbose:
        print(f"\n{'═' * 70}")
        print(f"  Company Linking — Fuzzy Stage (threshold={threshold})")
        print(f"{'═' * 70}")
        print(f"  Примеров:   {total}")
        print(f"  TP: {tp}   FP: {fp}   FN: {fn}   TN: {tn}")
        print(f"  Precision:  {precision:.4f}")
        print(f"  Recall:     {recall:.4f}")
        print(f"  F1:         {f1:.4f}")
        print(f"  Accuracy:   {accuracy:.4f}")

        # Статистика по типам примеров
        fuzzy_cases    = [c for c in cases if c["method"] == "fuzzy"]
        gc_cases       = [c for c in cases if c["method"] == "gigachat"]
        none_cases     = [c for c in cases if c["method"] == "none"]
        print(f"\n  Типы кейсов: fuzzy={len(fuzzy_cases)}  gigachat={len(gc_cases)}  none={len(none_cases)}")
        print(f"  (gigachat-кейсы — ожидаемо сложнее для fuzzy, Stage 2 их перекрывает)")

        if errors:
            print(f"\n  Ошибки ({len(errors)}):")
            print(f"  {'ID':>4}  {'Сущность':<30}  {'Exp':>5}  {'Got':>5}  {'Метод':<10}  Тип")
            print(f"  {'─' * 65}")
            for eid, ent, exp, got, mth, etype in errors:
                print(f"  {eid:>4}  {ent:<30}  {str(exp):>5}  {str(got):>5}  {mth:<10}  {etype}")
        else:
            print("\n  Нет ошибок!")
        print(f"\n{'═' * 70}\n")

    return {
        "threshold": threshold,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": precision, "recall": recall, "f1": f1, "accuracy": accuracy,
    }


# ── Кривая F1 по порогу ──────────────────────────────────────────────────────

def threshold_curve(companies: list[dict], cases: list[dict]) -> None:
    """Выводит F1 / Precision / Recall для порогов от 70 до 100."""
    print(f"\n{'═' * 65}")
    print("  Зависимость качества от порога fuzzy (только fuzzy+none кейсы)")
    print(f"{'═' * 65}")
    print(f"  {'Порог':>6}  {'Precision':>10}  {'Recall':>8}  {'F1':>8}  {'Acc':>8}")
    print(f"  {'─' * 50}")

    # Оцениваем только на fuzzy+none кейсах (gigachat-кейсы не должны находить Stage 1)
    relevant = [c for c in cases if c["method"] in ("fuzzy", "none")]
    best_f1 = 0.0
    best_thr = DEFAULT_THRESHOLD

    for thr in range(70, 101, 5):
        m = evaluate_threshold(companies, relevant, thr, verbose=False)
        mark = " ←" if m["f1"] > best_f1 else ""
        if m["f1"] > best_f1:
            best_f1 = m["f1"]
            best_thr = thr
        print(f"  {thr:>6}  {m['precision']:>10.4f}  {m['recall']:>8.4f}  "
              f"{m['f1']:>8.4f}  {m['accuracy']:>8.4f}{mark}")

    print(f"\n  Оптимальный порог по F1: {best_thr} (F1={best_f1:.4f})")
    print(f"{'═' * 65}\n")


# ── Точка входа ──────────────────────────────────────────────────────────────

def main() -> None:
    threshold = DEFAULT_THRESHOLD
    if "--threshold" in sys.argv:
        idx = sys.argv.index("--threshold")
        threshold = int(sys.argv[idx + 1])

    data = json.loads(GOLD_PATH.read_text(encoding="utf-8"))
    companies = data["companies"]
    cases     = data["cases"]

    if "--curve" in sys.argv or "--threshold" not in sys.argv:
        threshold_curve(companies, cases)

    evaluate_threshold(companies, cases, threshold)


if __name__ == "__main__":
    main()
