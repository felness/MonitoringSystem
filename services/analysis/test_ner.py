"""
Быстрая проверка NER-модели локально.

Запуск:
    cd services/analysis
    python test_ner.py           # авто-выбор провайдера
    python test_ner.py --cpu     # принудительно CPU (для диагностики CoreML)
    python test_ner.py --debug   # печатает топ-3 лейбла для каждого токена
"""
import asyncio
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from transformers import AutoTokenizer

MODEL_PATH = Path(__file__).parent / "analysis/models/ner_model/1/model.onnx"
TOKENIZER_NAME = "Davlan/bert-base-multilingual-cased-ner-hrl"
MAX_LEN = 128

LABEL_MAP = {
    0: "O",
    1: "B-PER", 2: "I-PER",
    3: "B-ORG", 4: "I-ORG",
    5: "B-LOC", 6: "I-LOC",
    7: "B-MISC", 8: "I-MISC",
}

TEXTS = [
    "Газпром отчитался о рекордной прибыли за третий квартал",
    "Лукойл и Роснефть подписали соглашение о сотрудничестве",
    "Центральный банк России повысил ключевую ставку",
    "Сбербанк запустил новый сервис для малого бизнеса",
    "ВТБ и Альфа-Банк договорились об объединении",
    "ЦБ отчитался о принятии кредита банком ВТБ"
]

force_cpu = "--cpu" in sys.argv
debug = "--debug" in sys.argv


def main() -> None:
    providers = ["CPUExecutionProvider"] if force_cpu else None

    print(f"Loading tokenizer: {TOKENIZER_NAME}")
    tokenizer = AutoTokenizer.from_pretrained(TOKENIZER_NAME)

    print(f"Loading model: {MODEL_PATH}")
    opts = ort.SessionOptions()
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    session = ort.InferenceSession(str(MODEL_PATH), sess_options=opts, providers=providers)
    print(f"Active providers: {session.get_providers()}")
    print(f"Model inputs: {[i.name for i in session.get_inputs()]}")
    print()

    enc = tokenizer(
        TEXTS,
        return_tensors="np",
        padding="max_length",
        max_length=MAX_LEN,
        truncation=True,
    )

    feed = {
        "input_ids":      enc["input_ids"].astype(np.int64),
        "attention_mask": enc["attention_mask"].astype(np.int64),
    }
    if "token_type_ids" in [i.name for i in session.get_inputs()]:
        feed["token_type_ids"] = enc["token_type_ids"].astype(np.int64)

    outputs = session.run(["logits"], feed)
    logits = outputs[0]                         # (batch, seq, 9)
    label_ids = logits.argmax(axis=-1)          # (batch, seq)

    print("=" * 60)
    for i, text in enumerate(TEXTS):
        tokens = tokenizer.convert_ids_to_tokens(enc["input_ids"][i])
        mask = enc["attention_mask"][i]

        if debug:
            print(f"Текст: {text}")
            for j, (tok, lid, m) in enumerate(zip(tokens, label_ids[i], mask)):
                if m == 0 or tok in ("[CLS]", "[SEP]", "[PAD]"):
                    continue
                top3 = np.argsort(logits[i][j])[::-1][:3]
                top3_str = ", ".join(f"{LABEL_MAP[k]}={logits[i][j][k]:.2f}" for k in top3)
                print(f"  {tok:20s} → {LABEL_MAP[lid]:8s}  ({top3_str})")
            print()
        else:
            orgs = _extract_orgs(tokens, label_ids[i].tolist(), mask.tolist())
            print(f"  Текст : {text}")
            print(f"  Орг.  : {orgs if orgs else '—'}")
            print()


B_ENTITY = {3, 5}   # B-ORG, B-LOC
I_ENTITY = {4, 6}   # I-ORG, I-LOC


def _extract_orgs(tokens, label_ids, mask):
    orgs, current = [], []
    for tok, lid, m in zip(tokens, label_ids, mask):
        if m == 0 or tok in ("[CLS]", "[SEP]", "[PAD]"):
            if current:
                orgs.append("".join(current))
                current = []
            continue
        if lid in B_ENTITY:
            if current:
                orgs.append("".join(current))
            current = [tok.lstrip("#")]
        elif lid in I_ENTITY and current:
            current.append(tok[2:] if tok.startswith("##") else " " + tok)
        else:
            if current:
                orgs.append("".join(current))
                current = []
    if current:
        orgs.append("".join(current))

    seen, result = set(), []
    for org in orgs:
        org = org.strip()
        if org and org not in seen:
            seen.add(org)
            result.append(org)
    return result


if __name__ == "__main__":
    main()
