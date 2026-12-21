"""Exact-span evaluation against independently authored synthetic labels."""
import json
from pathlib import Path

from app.models.schemas import CATEGORIES, EvaluationResponse

SAMPLES = Path(__file__).resolve().parents[3] / "sample_data" / "sample_messages.json"


def load_samples():
    return json.loads(SAMPLES.read_text(encoding="utf-8"))


def scores(tp: int, fp: int, fn: int) -> dict:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"true_positives": tp, "false_positives": fp, "missed": fn,
            "precision": precision, "recall": recall, "f1": f1}


def evaluate(detector, sample_ids=None) -> EvaluationResponse:
    samples = load_samples()
    if sample_ids is not None:
        known = {s["id"] for s in samples}
        if not set(sample_ids) <= known:
            raise ValueError("Unknown sample")
        samples = [s for s in samples if s["id"] in sample_ids]
    totals = {kind: [0, 0, 0] for kind in CATEGORIES}
    cases = []
    for sample in samples:
        truth = {(e["type"], e["start"], e["end"]) for e in sample["entities"]}
        predicted = {(d.type, d.start, d.end) for d in detector.detect(sample["message"])}
        tp, fp, fn = truth & predicted, predicted - truth, truth - predicted
        for index, items in enumerate((tp, fp, fn)):
            for kind, _, _ in items:
                totals.setdefault(kind, [0, 0, 0])
                totals[kind][index] += 1

        def describe(items):
            return [{"type": kind, "start": start, "end": end,
                     "text": sample["message"][start:end]} for kind, start, end in sorted(items)]

        cases.append({"id": sample["id"], "message": sample["message"],
                      "detected": describe(tp), "false_positives": describe(fp),
                      "missed": describe(fn),
                      "true_negative": not truth and not predicted})
    overall = [sum(v[i] for v in totals.values()) for i in range(3)]
    return EvaluationResponse(**scores(*overall),
                              categories={k: scores(*v) for k, v in totals.items()}, cases=cases)

