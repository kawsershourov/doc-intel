"""Run the labelled dataset through the production pipeline and score it.

    python -m eval.run_eval --dataset eval/dataset --provider heuristic
    python -m eval.run_eval --report            # render docs/evaluation-report.md from docs/eval/*.json

Each file goes through the same path as an upload: magic-byte detection (a rejection there is a
failure with that code), then `run_pipeline` against a fresh `docintel_eval` database, with no queue.
Files run one at a time in label order, so duplicate detection sees earlier invoices exactly as it
would in production. Wall time per document covers detection through indexing.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import platform
import shutil
import subprocess
import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import selectinload

from app.config import Settings
from app.db.models import Document, Invoice
from app.extraction.providers.base import get_provider
from app.processing.detect import detect_file_type
from app.processing.types import ProcessingError
from app.reconciliation.matcher import normalize_invoice_number
from app.search.embeddings import get_embedder
from app.services.pipeline_service import run_pipeline
from eval.metrics import field_match, line_item_f1, summarize

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent
FIELDS = ("invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency")
SPREADSHEETS = {"xlsx", "xls", "csv"}


# ------------------------------------------------------------------ database

async def fresh_database(url: str) -> None:
    """Create the eval database if needed, wipe it and migrate to head."""
    base, name = url.rsplit("/", 1)
    admin = create_async_engine(f"{base}/postgres", isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        exists = (await conn.execute(text("select 1 from pg_database where datname = :n"), {"n": name})).scalar()
        if not exists:
            await conn.execute(text(f'CREATE DATABASE "{name}"'))
    await admin.dispose()
    eng = create_async_engine(url)
    async with eng.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
    await eng.dispose()
    from alembic.config import Config

    from alembic import command

    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    await asyncio.to_thread(command.upgrade, cfg, "head")


# ------------------------------------------------------------------ scoring one document

def _pred_fields(inv: Invoice) -> dict[str, Any]:
    return {"invoice_number": inv.invoice_number, "invoice_date": inv.invoice_date,
            "supplier_name": inv.supplier_name, "customer_name": inv.customer_name,
            "subtotal": inv.subtotal, "tax": inv.tax, "total": inv.total, "currency": inv.currency}


def _pred_lines(inv: Invoice) -> list[dict]:
    return [{"description": li.description, "amount": li.amount} for li in inv.line_items]


def _flagged(inv: Invoice) -> list[str]:
    # A seeded MISSING_FIELD is always the customer; a missing date or total is an extraction miss instead.
    return sorted({i.code for i in inv.issues if i.code != "MISSING_FIELD" or i.field == "customer_name"})


def _pair(label: dict, preds: list[Invoice], spreadsheet: bool) -> list[tuple[dict, Invoice | None]]:
    """Match labelled invoices to predictions: spreadsheets by invoice number then row order,
    documents by first page then page overlap."""
    left = list(preds)
    pairs: list[tuple[dict, Invoice | None]] = []
    for lab in label["invoices"]:
        hit = None
        if spreadsheet:
            want = normalize_invoice_number(lab["fields"]["invoice_number"])
            hit = next((p for p in left if p.invoice_number_norm == want), None)
        else:
            hit = next((p for p in left if p.page_start == lab["page_start"]), None) or next(
                (p for p in left if p.page_start <= lab["page_end"] and p.page_end >= lab["page_start"]), None)
        if hit is None and spreadsheet and left:
            hit = left[0]
        if hit is not None:
            left.remove(hit)
        pairs.append((lab, hit))
    return pairs


def score_invoice(lab: dict, pred: Invoice | None) -> dict[str, Any]:
    got = _pred_fields(pred) if pred else dict.fromkeys(FIELDS)
    exp = lab["fields"]
    correct = {f: field_match(f, got[f], exp[f]) for f in FIELDS}
    hallucinated = [f for f in FIELDS if exp[f] is None and got[f] is not None]
    gold_lines = lab["line_items"]
    return {
        "correct": correct, "hallucinated": hallucinated,
        "label_nulls": sum(1 for f in FIELDS if exp[f] is None),
        "line_f1": line_item_f1(_pred_lines(pred) if pred else [], gold_lines) if gold_lines else None,
        "seeded": lab["seeded_issues"], "flagged": _flagged(pred) if pred else [],
        "page_start": lab["page_start"], "matched": pred is not None,
        "needs_review": bool(pred.needs_review) if pred else None,
        "wrong": {f: [None if got[f] is None else str(got[f]), exp[f]] for f in FIELDS if not correct[f]},
    }


# ------------------------------------------------------------------ the run

async def evaluate(dataset: Path, settings: Settings, *, skip_big: bool, limit: int | None) -> list[dict]:
    labels = json.loads((dataset / "labels.json").read_text())
    labels.sort(key=lambda e: e["category"] == "big_pdf")  # the big PDF last, so it never blocks the rest
    if skip_big:
        labels = [e for e in labels if e["category"] != "big_pdf"]
    if limit:
        labels = labels[:limit]
    await fresh_database(settings.database_url)
    engine = create_async_engine(settings.database_url, pool_size=5)
    provider, embedder = get_provider(settings), get_embedder(settings)
    await asyncio.to_thread(embedder.embed, ["warm-up"])  # model load is not document time
    results = []
    try:
        for n, label in enumerate(labels, 1):
            r = await _one(engine, dataset / "files" / label["file"], label, settings, provider, embedder)
            results.append(r)
            print(f"[{n}/{len(labels)}] {label['file']}: {r['status']} {r['error_code'] or ''} "
                  f"{r['seconds']:.2f}s, {len(r['invoices']) - r['missing_invoices']}/{len(r['invoices'])} invoices",
                  flush=True)
    finally:
        await engine.dispose()
    return results


async def _one(engine, path: Path, label: dict, settings: Settings, provider, embedder) -> dict[str, Any]:
    base = {"file": label["file"], "category": label["category"], "layout": label.get("layout"),
            "expected_status": label["expected_status"], "expected_error": label.get("expected_error")}
    t0 = time.perf_counter()
    stored = Path(settings.storage_dir) / f"{uuid.uuid4().hex}{path.suffix.lower()}"
    shutil.copyfile(path, stored)
    try:
        file_type = await asyncio.to_thread(detect_file_type, stored, path.name)
    except ProcessingError as exc:  # rejected at upload, as the API would
        stored.unlink(missing_ok=True)
        return {**base, "status": "failed", "error_code": exc.code, "stage": "upload",
                "seconds": time.perf_counter() - t0, "pages": 0, "invoices": [],
                "missing_invoices": 0, "extra_invoices": 0}
    async with AsyncSession(engine, expire_on_commit=False) as s:
        doc = Document(filename=path.name, stored_path=str(stored), sha256=uuid.uuid4().hex,
                       file_type=file_type.value, size_bytes=path.stat().st_size, status="queued")
        s.add(doc)
        await s.commit()
        try:
            await run_pipeline(s, doc.id, settings=settings, provider=provider, embedder=embedder)
        except Exception as exc:  # unexpected errors are recorded on the document by the pipeline
            print(f"  unexpected {type(exc).__name__}: {exc}"[:300])
        seconds = time.perf_counter() - t0
    async with AsyncSession(engine) as s:
        doc = await s.get(Document, doc.id)
        preds = (await s.execute(select(Invoice).where(Invoice.document_id == doc.id)
                                 .options(selectinload(Invoice.line_items), selectinload(Invoice.issues))
                                 .order_by(Invoice.page_start))).scalars().all()
        pairs = _pair(label, list(preds), label["category"] in SPREADSHEETS)
        invoices = [score_invoice(lab, p) for lab, p in pairs]
        matched = sum(1 for _, p in pairs if p is not None)
        return {**base, "status": doc.status, "error_code": doc.error_code, "stage": None,
                "seconds": seconds, "pages": doc.page_count or 0, "invoices": invoices,
                "missing_invoices": len(pairs) - matched, "extra_invoices": len(preds) - matched,
                "warnings": doc.warnings[:5]}


def _machine() -> dict[str, Any]:
    mem = None
    with contextlib.suppress(OSError, ValueError, subprocess.CalledProcessError):
        mem = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True,
                                 check=True).stdout) // 2**30
    return {"platform": platform.platform(), "machine": platform.machine(), "cpus": os.cpu_count(),
            "ram_gb": mem, "python": platform.python_version()}


def build_output(results: list[dict], settings: Settings, provider: str) -> dict[str, Any]:
    main = [r for r in results if r["category"] != "big_pdf"]
    big = [r for r in results if r["category"] == "big_pdf"]
    out = {"provider": provider, "model": settings.llm_model if provider != "heuristic" else None,
           "ran_at": datetime.now(UTC).isoformat(timespec="seconds"), "machine": _machine(),
           "ocr_dpi": settings.ocr_dpi, "embedding_backend": settings.embedding_backend,
           "summary": summarize(main), "by_category": {}, "big_pdf": None, "documents": results}
    for cat in sorted({r["category"] for r in main}):
        s = summarize([r for r in main if r["category"] == cat])
        out["by_category"][cat] = {"files": s["documents"]["total"], "success_rate": s["documents"]["success_rate"],
                                   "field_accuracy": s["fields"]["overall"], "line_f1": s["line_items"]["mean_f1"],
                                   "invoices": s["fields"]["n_invoices"],
                                   "missing": s["documents"]["invoices_missing"],
                                   "mean_s": s["timing"]["all"]["mean_s"],
                                   "per_page_s": s["timing"]["all"]["per_page_mean_s"]}
    if big:
        b = big[0]
        s = summarize(big)
        out["big_pdf"] = {"file": b["file"], "status": b["status"], "pages": b["pages"],
                          "wall_s": b["seconds"], "pages_per_s": b["pages"] / b["seconds"] if b["seconds"] else None,
                          "invoices_found": len(b["invoices"]) - b["missing_invoices"] + b["extra_invoices"],
                          "invoices_labelled": len(b["invoices"]), "field_accuracy": s["fields"]["overall"],
                          "line_f1": s["line_items"]["mean_f1"]}
    return out


# ------------------------------------------------------------------ report

def _p(v: float | None, digits: int = 1) -> str:
    return "–" if v is None else f"{v * 100:.{digits}f}%"


def _s(v: float | None) -> str:
    return "–" if v is None else (f"{v:.2f} s" if v < 100 else f"{v:,.0f} s")


def _frac(review: dict, kind: str) -> str:
    n, d = review[f"{kind}_routed"], review[kind]
    return f"{_p(n / d if d else None)} ({n}/{d})"


def render_report(runs: list[dict], notes: str) -> str:
    runs = sorted(runs, key=lambda r: r["provider"] != "heuristic")
    m = runs[0]["machine"]
    L = ["# Evaluation report", "",
         "Generated by `python -m eval.run_eval --report` from the run files in `docs/eval/`. Every number below "
         "was measured; nothing is estimated or copied from elsewhere.", "",
         f"- Dataset: `backend/eval/dataset/labels.json` (seed 42), {runs[0]['summary']['documents']['total']} files "
         f"plus one 1,000-page PDF; regenerate with `make eval-data`.",
         f"- Machine: {m['platform']}, {m['cpus']} CPU cores, {m['ram_gb']} GB RAM, Python {m['python']}.",
         "- Runs: " + "; ".join(f"`{r['provider']}`{' (' + r['model'] + ')' if r.get('model') else ''} at "
                                f"{r['ran_at']}" for r in runs) + ".", ""]
    L += ["## Headline numbers", "", "| Metric | " + " | ".join(r["provider"] for r in runs) + " |",
          "|---|" + "---|" * len(runs)]

    def row(name: str, fn) -> None:
        L.append(f"| {name} | " + " | ".join(fn(r) for r in runs) + " |")

    row("Document success rate (outcome as labelled)", lambda r: _p(r["summary"]["documents"]["success_rate"]))
    row("Unexpected failure rate", lambda r: _p(r["summary"]["documents"]["unexpected_failure_rate"]))
    row("Field accuracy, all 8 fields", lambda r: _p(r["summary"]["fields"]["overall"]))
    row("Line-item F1 (documents with line items)", lambda r: _p(r["summary"]["line_items"]["mean_f1"]))
    row("Hallucination rate (value where the label is null)", lambda r: _p(r["summary"]["hallucination"]["rate"])
        + f" ({r['summary']['hallucination']['count']}/{r['summary']['hallucination']['label_nulls']})")
    row("Invoices with a planted defect that reached review", lambda r: _frac(r["summary"]["review"], "seeded"))
    row("Clean invoices sent to review (review load)", lambda r: _frac(r["summary"]["review"], "clean"))
    row("Invoices not found / extra", lambda r: f"{r['summary']['documents']['invoices_missing']} / "
        f"{r['summary']['documents']['invoices_extra']}")
    row("Time per document, p50 / p95", lambda r: f"{_s(r['summary']['timing']['all']['p50_s'])} / "
        f"{_s(r['summary']['timing']['all']['p95_s'])}")
    row("1,000-page PDF wall time", lambda r: _s((r.get("big_pdf") or {}).get("wall_s")))
    row("1,000-page PDF throughput", lambda r: "–" if not r.get("big_pdf") else f"{r['big_pdf']['pages_per_s']:.1f} pages/s")
    L.append("")

    L += ["## Field accuracy", "", "| Field | " + " | ".join(r["provider"] for r in runs) + " |",
          "|---|" + "---|" * len(runs)]
    for f in FIELDS:
        row(f"`{f}`", lambda r, f=f: _p(r["summary"]["fields"]["per_field"].get(f)))
    L.append("")

    for r in runs:
        L += [f"## By file type: {r['provider']}", "",
              "| Category | Files | Success | Invoices (missed) | Field accuracy | Line F1 | Mean time | Per page |",
              "|---|---|---|---|---|---|---|---|"]
        for cat, c in r["by_category"].items():
            L.append(f"| {cat} | {c['files']} | {_p(c['success_rate'], 0)} | {c['invoices']} ({c['missing']}) | "
                     f"{_p(c['field_accuracy'])} | {_p(c['line_f1'])} | {_s(c['mean_s'])} | {_s(c['per_page_s'])} |")
        b = r.get("big_pdf")
        if b:
            L.append(f"| big_pdf (1,000 pages) | 1 | {b['status']} | {b['invoices_labelled']} "
                     f"({b['invoices_labelled'] - min(b['invoices_found'], b['invoices_labelled'])}) | "
                     f"{_p(b['field_accuracy'])} | {_p(b['line_f1'])} | {_s(b['wall_s'])} | "
                     f"{_s(b['wall_s'] / b['pages'] if b['pages'] else None)} |")
        L.append("")

    L += ["## Validation on seeded defects", "",
          "Recall: of the invoices where a defect was planted on purpose, the share the system flagged. "
          "False alarms: clean invoices flagged with that code.", "",
          "| Defect | " + " | ".join(f"{r['provider']} recall | {r['provider']} false alarms" for r in runs) + " |",
          "|---|" + "---|---|" * len(runs)]
    codes = sorted({c for r in runs for c in r["summary"]["validation"]})
    for code in codes:
        cells = []
        for r in runs:
            v = r["summary"]["validation"].get(code, {})
            fa = r["summary"]["validation_false_alarms"]
            cells += [f"{_p(v.get('recall'), 0)} ({v.get('flagged', 0)}/{v.get('seeded', 0)})",
                      f"{fa.get(code, 0)} of {fa['clean_invoices']}"]
        L.append(f"| `{code}` | " + " | ".join(cells) + " |")
    L.append("")

    L += ["## Every unexpected outcome", ""]
    for r in runs:
        bad = [d for d in r["documents"] if d["category"] != "big_pdf" and (
            d["status"] != d["expected_status"] or (d["status"] == "failed" and d["error_code"] != d["expected_error"]))]
        L.append(f"**{r['provider']}:** " + ("none." if not bad else ""))
        for d in bad:
            L.append(f"- `{d['file']}`: expected {d['expected_status']}"
                     f"{' (' + d['expected_error'] + ')' if d['expected_error'] else ''}, got {d['status']}"
                     f"{' (' + d['error_code'] + ')' if d['error_code'] else ''}")
        L.append("")
    L += ["## Most frequent field errors", ""]
    for r in runs:
        L.append(f"**{r['provider']}** (field: count, by category)")
        tally: dict[str, dict[str, int]] = {}
        for d in r["documents"]:
            if d["category"] == "big_pdf":
                continue
            for inv in d["invoices"]:
                for f in inv["wrong"]:
                    tally.setdefault(f, {}).setdefault(d["category"], 0)
                    tally[f][d["category"]] += 1
        for f, cats in sorted(tally.items(), key=lambda kv: -sum(kv[1].values())):
            L.append(f"- `{f}`: {sum(cats.values())} ("
                     + ", ".join(f"{c} {n}" for c, n in sorted(cats.items(), key=lambda kv: -kv[1])) + ")")
        L.append("")
    if notes.strip():
        L += [notes.strip(), ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", type=Path, default=BACKEND / "eval" / "dataset")
    ap.add_argument("--provider", choices=["anthropic", "openai", "heuristic"], default="heuristic")
    ap.add_argument("--model", default=None)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--db-url", default="postgresql+asyncpg://localhost:5432/docintel_eval")
    ap.add_argument("--embedding", choices=["fastembed", "hash"], default="fastembed")
    ap.add_argument("--skip-big", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--report", action="store_true", help="render docs/evaluation-report.md from docs/eval/*.json")
    a = ap.parse_args()
    eval_dir = REPO / "docs" / "eval"
    if a.report:
        runs = [json.loads(p.read_text()) for p in sorted(eval_dir.glob("*.json"))]
        notes_file = BACKEND / "eval" / "report_notes.md"
        notes = notes_file.read_text() if notes_file.exists() else ""
        (REPO / "docs" / "evaluation-report.md").write_text(render_report(runs, notes))
        print(f"wrote docs/evaluation-report.md from {len(runs)} run(s)")
        return
    with tempfile.TemporaryDirectory(prefix="doc-intel-eval-") as tmp:
        overrides: dict[str, Any] = {"database_url": a.db_url, "llm_provider": a.provider, "storage_dir": Path(tmp),
                                     "embedding_backend": a.embedding}
        if a.model:
            overrides["llm_model"] = a.model
        settings = Settings(**overrides)
        results = asyncio.run(evaluate(a.dataset, settings, skip_big=a.skip_big, limit=a.limit))
    out = build_output(results, settings, a.provider)
    path = a.out or eval_dir / f"{a.provider}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, default=str) + "\n")
    s = out["summary"]
    print(json.dumps({"success_rate": s["documents"]["success_rate"], "field_accuracy": s["fields"]["overall"],
                      "line_f1": s["line_items"]["mean_f1"], "hallucination": s["hallucination"],
                      "big_pdf": out["big_pdf"]}, indent=1, default=str))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
