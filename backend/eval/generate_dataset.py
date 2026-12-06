"""Generate the labelled synthetic evaluation dataset.

    python -m eval.generate_dataset --out eval/dataset --seed 42 [--big-pages 1000] [--count-scale 1.0]

Writes `<out>/files/*` and `<out>/labels.json`: one entry per file with the ground-truth invoices
(canonical values, page ranges, line items), the expected processing outcome and the defects seeded
on purpose (TOTAL_MISMATCH, SUBTOTAL_LINE_MISMATCH, DUPLICATE_INVOICE, MISSING_FIELD).
Labels describe what the document actually shows: a seeded wrong total is labelled with the wrong
number printed on the page; validation is expected to flag it.
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import random
import shutil
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, ClassVar

import pymupdf

from eval.templates import (
    LAYOUTS,
    Invoice,
    InvoiceFactory,
    degrade,
    draw_continuation,
    draw_page,
    image_bytes,
    rasterize,
    seed_issue,
)

CATEGORY_COUNTS = {"digital_pdf": 15, "scanned_pdf": 10, "photo": 10, "tiff": 3, "xlsx": 6, "xls": 3, "csv": 5}
SEED_COUNTS = {"TOTAL_MISMATCH": 6, "SUBTOTAL_LINE_MISMATCH": 3, "MISSING_FIELD": 2}
DUPLICATES = 4
FILE_TYPES = {"digital_pdf": "pdf", "scanned_pdf": "pdf", "big_pdf": "pdf", "tiff": "tiff", "xlsx": "xlsx",
              "xls": "xls", "csv": "csv"}


class _Builder:
    def __init__(self, out: Path, rng: random.Random, count_scale: float) -> None:
        self.files = out / "files"
        self.files.mkdir(parents=True, exist_ok=True)
        self.rng = rng
        self.fac = InvoiceFactory(rng)
        self.scale = lambda n: max(1, round(n * count_scale))
        self.seeds = [c for c, n in SEED_COUNTS.items() for _ in range(self.scale(n))]
        rng.shuffle(self.seeds)
        self.dup_budget = self.scale(DUPLICATES)
        self.clean: list[Invoice] = []  # unseeded invoices that a later file may duplicate

    # -------------------------------------------------------------- invoices for one file

    def invoices(self, k: int, *, has_lines: bool, allow_dup: bool) -> list[Invoice]:
        invs = [self.fac.new() for _ in range(k)]
        seed = next((s for s in self.seeds if has_lines or s != "SUBTOTAL_LINE_MISMATCH"), None)
        if seed:
            self.seeds.remove(seed)
            seed_issue(invs[-1], seed, self.rng)
        if allow_dup and self.dup_budget and self.clean:
            dup = copy.deepcopy(self.rng.choice(self.clean))
            dup.seeded_issues = ["DUPLICATE_INVOICE"]
            invs[0] = dup
            self.dup_budget -= 1
        return invs

    def remember(self, invs: list[Invoice]) -> None:
        self.clean.extend(i for i in invs if not i.seeded_issues)

    # -------------------------------------------------------------- PDFs and images

    def _pdf_pages(self, invs: list[Invoice], layout: str, continuation_p: float) -> tuple[pymupdf.Document, list]:
        doc = pymupdf.open()
        labels = []
        for inv in invs:
            start = doc.page_count + 1
            draw_page(doc, LAYOUTS[layout](inv, self.rng))
            if self.rng.random() < continuation_p:
                draw_continuation(doc, 2)
            labels.append(inv.label(start, doc.page_count))
        return doc, labels

    def digital_pdf(self, i: int, invs: list[Invoice]) -> dict[str, Any]:
        layout = list(LAYOUTS)[i % 3]
        doc, labels = self._pdf_pages(invs, layout, 0.25)
        name = f"digital-{i:02d}-{layout}.pdf"
        doc.save(self.files / name, garbage=3, deflate=True)
        return {"file": name, "layout": layout, "invoices": labels}

    def scanned_pdf(self, i: int, invs: list[Invoice]) -> dict[str, Any]:
        layout = list(LAYOUTS)[(i + 1) % 3]
        src, labels = self._pdf_pages(invs, layout, 0.2)
        out = pymupdf.open()
        r = self.rng
        for page in src:
            img = degrade(rasterize(page, 200), r, noise=r.uniform(0.02, 0.07), blur=r.uniform(0.3, 0.9),
                          rotate=r.choice([-1, 1]) * r.uniform(1, 4))
            p = out.new_page(width=page.rect.width, height=page.rect.height)
            p.insert_image(p.rect, stream=image_bytes(img, "JPEG", 80))
        name = f"scanned-{i:02d}-{layout}.pdf"
        out.save(self.files / name, garbage=3, deflate=True)
        return {"file": name, "layout": layout, "invoices": labels}

    def photo(self, i: int, invs: list[Invoice], low_quality: bool) -> dict[str, Any]:
        layout = list(LAYOUTS)[(i + 2) % 3]
        src, labels = self._pdf_pages(invs[:1], layout, 0.0)
        r = self.rng
        img = degrade(rasterize(src[0], 100 if low_quality else 150), r, noise=r.uniform(0.02, 0.05),
                      blur=0.6 if low_quality else r.uniform(0, 0.5), rotate=r.uniform(-3, 3), shading=True)
        fmt, ext = ("JPEG", "jpg") if low_quality or i % 2 else ("PNG", "png")
        name = f"photo-{i:02d}-{layout}{'-lowq' if low_quality else ''}.{ext}"
        (self.files / name).write_bytes(image_bytes(img, fmt, 30 if low_quality else 85))
        return {"file": name, "layout": layout, "invoices": labels, "file_type": "jpeg" if ext == "jpg" else "png"}

    def tiff(self, i: int, invs: list[Invoice]) -> dict[str, Any]:
        layout = list(LAYOUTS)[i % 3]
        r = self.rng
        frames, labels = [], []
        for n, inv in enumerate(invs, start=1):
            doc = pymupdf.open()
            draw_page(doc, LAYOUTS[layout](inv, r))
            frames.append(degrade(rasterize(doc[0], 200), r, noise=0.02, blur=0.4, rotate=r.uniform(-1.5, 1.5)))
            labels.append(inv.label(n, n))
        name = f"fax-{i:02d}-{layout}.tiff"
        frames[0].save(self.files / name, save_all=True, append_images=frames[1:], compression="tiff_deflate")
        return {"file": name, "layout": layout, "invoices": labels}

    # -------------------------------------------------------------- spreadsheets

    HEADERS: ClassVar[list[list[str]]] = [
        ["Invoice No", "Invoice Date", "Supplier", "Customer", "Subtotal", "Tax", "Total", "Currency"],
        ["Invoice #", "Date", "Vendor", "Client", "Net", "VAT", "Gross", "Ccy"],
        ["Document No", "Issue Date", "Vendor Name", "Customer Name", "Net Amount", "VAT Amount", "Invoice Total",
         "Currency"],
    ]

    @staticmethod
    def _register_row(inv: Invoice, as_numbers: bool, decimal_comma: bool = False) -> list[Any]:
        def m(v: Decimal) -> Any:
            if as_numbers:
                return float(v)
            return str(v).replace(".", ",") if decimal_comma else str(v)
        return [inv.invoice_number, inv.invoice_date if as_numbers else inv.invoice_date.isoformat(),
                inv.supplier_name, inv.customer_name or "", m(inv.subtotal), m(inv.tax), m(inv.total), inv.currency]

    @staticmethod
    def _register_labels(invs: list[Invoice], sheet_no: int) -> list[dict]:
        out = []
        for inv in invs:
            lab = inv.label(sheet_no, sheet_no)
            lab["line_items"] = []  # registers list totals only
            out.append(lab)
        return out

    def xlsx(self, i: int) -> dict[str, Any]:
        from openpyxl import Workbook

        variant = i % 3
        wb = Workbook()
        wb.remove(wb.active)
        labels: list[dict] = []
        if variant in (0, 1):
            per_sheet = [self.invoices(self.rng.randint(3, 7), has_lines=False, allow_dup=True)]
            if variant == 1:
                per_sheet.append(self.invoices(self.rng.randint(2, 5), has_lines=False, allow_dup=False))
            for n, invs in enumerate(per_sheet, start=1):
                ws = wb.create_sheet(["Jan-Jun", "Jul-Dec"][n - 1] if variant == 1 else "Register")
                if variant == 0:
                    ws.append(["Accounts payable register"])
                    ws.append([f"Exported {datetime(2026, 12, 1):%d %b %Y}"])
                    ws.append([])
                ws.append(self.HEADERS[i % 3])
                for inv in invs:
                    ws.append(self._register_row(inv, as_numbers=True))
                labels += self._register_labels(invs, n)
                self.remember(invs)
            if variant == 1:
                wb.create_sheet("Notes").append(["Figures exported from the AP system; see finance for queries."])
        else:
            invs = self.invoices(self.rng.randint(2, 4), has_lines=True, allow_dup=True)
            ws = wb.create_sheet("Lines")
            ws.append(["Invoice No", "Invoice Date", "Supplier", "Customer", "Description", "Qty", "Unit Price",
                       "Amount", "Subtotal", "Tax", "Total", "Currency"])
            for inv in invs:
                for k, li in enumerate(inv.line_items):
                    head = [inv.invoice_date, inv.supplier_name, inv.customer_name or ""] if k == 0 else ["", "", ""]
                    tail = [float(inv.subtotal), float(inv.tax), float(inv.total), inv.currency] if k == 0 else ["", "", "", ""]
                    ws.append([inv.invoice_number, *head, li["description"], float(Decimal(li["quantity"])),
                               float(Decimal(li["unit_price"])), float(Decimal(li["amount"])), *tail])
                labels.append(inv.label(1, 1))
            self.remember(invs)
        name = f"ledger-{i:02d}-{['register', 'multisheet', 'lines'][variant]}.xlsx"
        wb.save(self.files / name)
        return {"file": name, "layout": ["register", "multisheet", "lines"][variant], "invoices": labels}

    def xls(self, i: int) -> dict[str, Any]:
        import xlwt

        invs = self.invoices(self.rng.randint(3, 6), has_lines=False, allow_dup=True)
        wb = xlwt.Workbook()
        ws = wb.add_sheet("Invoices")
        for c, h in enumerate(self.HEADERS[(i + 1) % 3]):
            ws.write(0, c, h)
        for r, inv in enumerate(invs, start=1):
            for c, v in enumerate(self._register_row(inv, as_numbers=False)):
                ws.write(r, c, float(v) if c in (4, 5, 6) else v)
        name = f"legacy-{i:02d}.xls"
        wb.save(str(self.files / name))
        self.remember(invs)
        return {"file": name, "layout": "register", "invoices": self._register_labels(invs, 1)}

    def csv_file(self, i: int) -> dict[str, Any]:
        delim, enc = [(",", "utf-8"), (";", "cp1252"), ("\t", "utf-8-sig"), (",", "cp1252"), (";", "utf-8")][i % 5]
        invs = self.invoices(self.rng.randint(3, 8), has_lines=False, allow_dup=True)
        name = f"export-{i:02d}.csv"
        with open(self.files / name, "w", newline="", encoding=enc) as f:
            w = csv.writer(f, delimiter=delim)
            w.writerow(self.HEADERS[i % 3])
            for inv in invs:
                w.writerow(self._register_row(inv, as_numbers=False, decimal_comma=delim == ";"))
        self.remember(invs)
        return {"file": name, "layout": f"register delimiter={delim!r} encoding={enc}",
                "invoices": self._register_labels(invs, 1)}

    # -------------------------------------------------------------- corrupt files and the big PDF

    def corrupt(self) -> list[dict[str, Any]]:
        doc = pymupdf.open()
        draw_page(doc, LAYOUTS["classic"](self.fac.new(), self.rng))
        good = doc.tobytes()
        (self.files / "corrupt-truncated.pdf").write_bytes(good[:300])
        doc.save(self.files / "corrupt-encrypted.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256,
                 user_pw="secret", owner_pw="owner")
        (self.files / "corrupt-empty.pdf").write_bytes(b"")
        (self.files / "corrupt-text-renamed.pdf").write_text("This is a plain text note saved with a .pdf name.\n")
        (self.files / "corrupt-broken.xlsx").write_bytes(b"PK\x03\x04" + bytes(self.rng.getrandbits(8) for _ in range(400)))
        spec = [("corrupt-truncated.pdf", "pdf", "CORRUPT_FILE"), ("corrupt-encrypted.pdf", "pdf", "ENCRYPTED_PDF"),
                ("corrupt-empty.pdf", "pdf", "EMPTY_FILE"), ("corrupt-text-renamed.pdf", "pdf", "UNSUPPORTED_TYPE"),
                ("corrupt-broken.xlsx", "xlsx", "CORRUPT_FILE")]
        return [{"file": f, "file_type": t, "category": "corrupt", "layout": None, "invoices": [],
                 "expected_status": "failed", "expected_error": code} for f, t, code in spec]

    def big_pdf(self, pages: int) -> dict[str, Any]:
        doc = pymupdf.open()
        labels = []
        r = self.rng
        for n in range(pages // 4):
            inv = self.fac.new(max_lines=4)
            start = doc.page_count + 1
            if n % 5 == 4:  # every fifth invoice arrives as a scan
                tmp = pymupdf.open()
                draw_page(tmp, LAYOUTS["classic"](inv, r))
                img = degrade(rasterize(tmp[0], 150), r, noise=0.02, blur=0.3, rotate=r.uniform(-1.5, 1.5))
                p = doc.new_page(width=595, height=842)
                p.insert_image(p.rect, stream=image_bytes(img, "JPEG", 75))
            else:
                draw_page(doc, LAYOUTS["classic"](inv, r))
            for c in range(3):
                draw_continuation(doc, c + 2)
            labels.append(inv.label(start, doc.page_count))
        name = f"big-{pages}-pages.pdf"
        doc.save(self.files / name, garbage=3, deflate=True)
        return {"file": name, "file_type": "pdf", "category": "big_pdf", "layout": "classic+continuation",
                "invoices": labels, "expected_status": "completed", "expected_error": None}


def generate(out: Path, *, seed: int = 42, count_scale: float = 1.0, big_pages: int = 0,
             sample: int = 0) -> list[dict[str, Any]]:
    out = Path(out)
    rng = random.Random(seed)
    b = _Builder(out, rng, count_scale)
    plan = [(cat, i) for cat, n in CATEGORY_COUNTS.items() for i in range(b.scale(n))]
    rng.shuffle(plan)
    low_quality = {i for i in range(b.scale(3))}
    multi = {i for i in range(b.scale(3))}
    entries: list[dict[str, Any]] = []
    for pos, (cat, i) in enumerate(plan):
        allow_dup = pos >= len(plan) // 3
        if cat == "digital_pdf":
            invs = b.invoices(rng.randint(2, 4) if i in multi else 1, has_lines=True, allow_dup=allow_dup)
            e = b.digital_pdf(i, invs)
        elif cat == "scanned_pdf":
            invs = b.invoices(rng.choice([1, 1, 2]), has_lines=True, allow_dup=allow_dup)
            e = b.scanned_pdf(i, invs)
        elif cat == "photo":
            invs = b.invoices(1, has_lines=True, allow_dup=allow_dup)
            e = b.photo(i, invs, low_quality=i in low_quality)
        elif cat == "tiff":
            invs = b.invoices(rng.randint(2, 3), has_lines=True, allow_dup=False)
            e = b.tiff(i, invs)
        elif cat == "xlsx":
            e = b.xlsx(i)
        elif cat == "xls":
            e = b.xls(i)
        else:
            e = b.csv_file(i)
        if cat in ("digital_pdf", "scanned_pdf", "photo", "tiff"):
            b.remember(invs)
        e.setdefault("file_type", FILE_TYPES.get(cat))
        e.update(category=cat, expected_status="completed", expected_error=None)
        entries.append(e)
    entries += b.corrupt()
    if big_pages >= 4:
        entries.append(b.big_pdf(big_pages))
    for e in entries:
        e["seeded_issues"] = sorted({c for inv in e["invoices"] for c in inv["seeded_issues"]})
    (out / "labels.json").write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n")
    if sample:
        _copy_sample(out, entries, sample)
    return entries


def _copy_sample(out: Path, entries: list[dict[str, Any]], n: int) -> None:
    """A small, committed subset (one or two per category, small files only) so reviewers can look."""
    dest = out / "sample"
    dest.mkdir(exist_ok=True)
    picked, per_cat = [], {}
    for e in entries:
        f = out / "files" / e["file"]
        if f.stat().st_size < 600_000 and per_cat.get(e["category"], 0) < 2 and len(picked) < n:
            per_cat[e["category"]] = per_cat.get(e["category"], 0) + 1
            picked.append(e["file"])
            shutil.copy2(f, dest / e["file"])
    (dest / "README.md").write_text("Sample of the generated evaluation files; labels for them are in "
                                    "../labels.json. Regenerate everything with `make eval-data`.\n\n"
                                    + "\n".join(f"- {p}" for p in picked) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("eval/dataset"))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--count-scale", type=float, default=1.0)
    ap.add_argument("--big-pages", type=int, default=0, help="also write one PDF with this many pages (multiple of 4)")
    ap.add_argument("--sample", type=int, default=10, help="copy this many small files to <out>/sample")
    a = ap.parse_args()
    entries = generate(a.out, seed=a.seed, count_scale=a.count_scale, big_pages=a.big_pages, sample=a.sample)
    n_inv = sum(len(e["invoices"]) for e in entries)
    print(f"{len(entries)} files, {n_inv} labelled invoices → {a.out / 'labels.json'}")


if __name__ == "__main__":
    main()
