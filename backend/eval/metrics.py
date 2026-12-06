"""Scoring rules for the evaluation: field matching, line-item F1 and the run summary."""

from __future__ import annotations

import re
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from rapidfuzz import fuzz
from rapidfuzz.utils import default_process

MONEY_FIELDS = ("subtotal", "tax", "total")
NAME_FIELDS = ("supplier_name", "customer_name")
SEEDED_CODES = ("TOTAL_MISMATCH", "SUBTOTAL_LINE_MISMATCH", "DUPLICATE_INVOICE", "MISSING_FIELD")
_CENT = Decimal("0.01")


def _norm(v: Any) -> str:
    return re.sub(r"\s+", " ", str(v)).strip().casefold()


def _dec(v: Any) -> Decimal | None:
    try:
        return Decimal(str(v)).quantize(_CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None


def field_match(field: str, predicted: Any, expected: Any) -> bool:
    """True when the prediction is right. A null label demands a null prediction (correct abstention)."""
    if expected is None or predicted is None:
        return expected is None and predicted is None
    if field in MONEY_FIELDS:
        p, e = _dec(predicted), _dec(expected)
        return p is not None and p == e
    if field == "invoice_date":
        return str(predicted)[:10] == str(expected)[:10]
    if field in NAME_FIELDS:
        return fuzz.token_set_ratio(predicted, expected, processor=default_process) >= 90
    return _norm(predicted) == _norm(expected)


def line_item_f1(pred: list[dict], gold: list[dict]) -> float:
    """Greedy one-to-one matching: amount within 0.01 and description similarity >= 80."""
    if not pred and not gold:
        return 1.0
    if not pred or not gold:
        return 0.0
    unused = list(range(len(gold)))
    matched = 0
    for p in pred:
        pa = _dec(p.get("amount"))
        for gi in unused:
            g = gold[gi]
            ga = _dec(g.get("amount"))
            if pa is None or ga is None or abs(pa - ga) > _CENT:
                continue
            if fuzz.ratio(p.get("description") or "", g.get("description") or "", processor=default_process) >= 80:
                unused.remove(gi)
                matched += 1
                break
    if not matched:
        return 0.0
    precision, recall = matched / len(pred), matched / len(gold)
    return 2 * precision * recall / (precision + recall)


def percentile(values: list[float], pct: float) -> float | None:
    """Linear interpolation between closest ranks (numpy's default)."""
    if not values:
        return None
    xs = sorted(values)
    k = (len(xs) - 1) * pct / 100
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def _rate(n: float, d: float) -> float | None:
    return n / d if d else None


def _timing(docs: list[dict]) -> dict[str, Any]:
    secs = [d["seconds"] for d in docs]
    per_page = [d["seconds"] / d["pages"] for d in docs if d.get("pages")]
    return {"n": len(docs), "mean_s": _rate(sum(secs), len(secs)),
            "p50_s": percentile(secs, 50), "p95_s": percentile(secs, 95),
            "per_page_mean_s": _rate(sum(per_page), len(per_page))}


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate per-document results (see run_eval) into the report's metrics."""
    n = len(results)
    ok = sum(1 for r in results if r["status"] == r["expected_status"]
             and (r["status"] != "failed" or r.get("error_code") == r.get("expected_error")))
    unexpected = sum(1 for r in results if r["status"] == "failed" and r["expected_status"] != "failed")

    field_hits: dict[str, list[bool]] = defaultdict(list)
    halluc = label_nulls = 0
    line_f1s: list[float] = []
    seeded: dict[str, int] = defaultdict(int)
    flagged: dict[str, int] = defaultdict(int)
    false_alarms: dict[str, int] = defaultdict(int)
    clean_invoices = 0
    review = {"seeded": 0, "seeded_routed": 0, "clean": 0, "clean_routed": 0}
    invoices = [inv for r in results for inv in r["invoices"]]
    for inv in invoices:
        for f, hit in inv["correct"].items():
            field_hits[f].append(hit)
        halluc += len(inv["hallucinated"])
        label_nulls += inv["label_nulls"]
        if inv.get("line_f1") is not None:
            line_f1s.append(inv["line_f1"])
        for code in inv["seeded"]:
            seeded[code] += 1
            flagged[code] += code in inv["flagged"]
        for code in set(inv["flagged"]) - set(inv["seeded"]):
            if code in SEEDED_CODES:
                false_alarms[code] += 1
        clean_invoices += not inv["seeded"]
        kind = "seeded" if inv["seeded"] else "clean"
        review[kind] += 1
        review[f"{kind}_routed"] += bool(inv.get("needs_review"))

    all_hits = [h for hits in field_hits.values() for h in hits]
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for r in results:
        by_cat[r["category"]].append(r)
    return {
        "documents": {"total": n, "success_rate": _rate(ok, n), "unexpected_failure_rate": _rate(unexpected, n),
                      "expected_failures": sum(1 for r in results if r["expected_status"] == "failed"),
                      "invoices_scored": len(invoices), "invoices_missing": sum(r.get("missing_invoices", 0) for r in results),
                      "invoices_extra": sum(r.get("extra_invoices", 0) for r in results)},
        "fields": {"per_field": {f: _rate(sum(h), len(h)) for f, h in field_hits.items()},
                   "overall": _rate(sum(all_hits), len(all_hits)), "n_invoices": len(invoices)},
        "hallucination": {"count": halluc, "label_nulls": label_nulls, "rate": _rate(halluc, label_nulls)},
        "line_items": {"mean_f1": _rate(sum(line_f1s), len(line_f1s)), "n": len(line_f1s)},
        "validation": {code: {"seeded": seeded[code], "flagged": flagged[code],
                              "recall": _rate(flagged[code], seeded[code])} for code in seeded},
        "validation_false_alarms": {"clean_invoices": clean_invoices, **dict(false_alarms)},
        "review": review,
        "timing": {"all": _timing(results), **{c: _timing(rs) for c, rs in sorted(by_cat.items())}},
    }
