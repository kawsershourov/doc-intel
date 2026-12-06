"""Generate a fresh, uniquely-numbered PDF + XLSX pair for the e2e run (run from backend/ with its venv)."""

import json
import sys
import time
from decimal import Decimal
from pathlib import Path

from tests.fixtures.factory import make_invoice, make_invoice_pdf, make_xlsx, register_rows

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
run = int(time.time()) % 1_000_000
first, second = make_invoice(run), make_invoice(run + 1)
broken = dict(second, total=f"{Decimal(second['total']) + Decimal('100.00'):.2f}")  # seeded arithmetic error
pdf = make_invoice_pdf(out / f"batch-{run}.pdf", [first, broken])
xlsx = make_xlsx(out / f"ledger-{run}.xlsx", {"Ledger": register_rows([first, second])})
(out / "run.json").write_text(json.dumps({
    "pdf": str(pdf), "xlsx": str(xlsx), "pdf_name": pdf.name, "xlsx_name": xlsx.name,
    "first": first["invoice_number"], "second": second["invoice_number"],
    "correct_total": second["total"], "wrong_total": broken["total"],
}))
print(out / "run.json")
