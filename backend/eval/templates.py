"""Invoice content and layouts for the synthetic evaluation dataset.

Everything is generated from built-in word lists with a seeded `random.Random`, so a seed always produces
the same documents. Values in labels are canonical (ISO dates, plain decimal strings); documents show
them the way real invoices do (symbols, thousands separators, European decimals, worded dates).
"""

from __future__ import annotations

import io
import random
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import numpy as np
import pymupdf
from PIL import Image, ImageFilter

SUPPLIERS = [
    "Acme Supplies Ltd", "Northwind Traders", "Contoso Office Supply", "Blue Harbor Logistics GmbH",
    "Fabrikam Industrial Inc", "Lumen Print & Copy", "Greenfield Catering LLC", "Orion IT Services",
    "Müller Werkzeuge GmbH", "Dhaka Paper Mills Ltd", "Sterling Facilities plc", "Pinnacle Cleaning Co",
    "Atlas Freight Corp", "Riverbend Electrical", "Cobalt Software Ltd", "Bramble & Finch Stationers",
]
CUSTOMERS = [
    "Globex Corporation", "Initech Ltd", "Umbrella Health Group", "Stark Retail plc", "Wayne Logistics",
    "Hooli Europe GmbH", "Vandelay Imports", "Soylent Foods", "Tyrell Manufacturing", "Gringotts Holdings",
]
PRODUCTS = [
    "A4 copy paper (box)", "Toner cartridge black", "Desk chair", "Monitor 27in", "USB-C dock",
    "Cleaning service (monthly)", "Freight Dhaka-Chittagong", "Catering lunch (per head)", "Laptop repair",
    "Software licence (annual)", "Network switch 24p", "Printer maintenance", "Courier delivery",
    "Whiteboard markers", "Office plants rental", "Security guard shift", "Cloud hosting (month)",
    "Consulting hours", "Packaging tape", "Pallet wrap", "Fuel surcharge", "Window cleaning",
    "Ergonomic keyboard", "Coffee beans 1kg", "Electrical inspection", "Bookkeeping hours",
]
CURRENCIES = ["USD", "USD", "USD", "EUR", "EUR", "GBP", "BDT"]
TAX_RATES = [Decimal("0.05"), Decimal("0.075"), Decimal("0.10"), Decimal("0.15"), Decimal("0.20")]
SYMBOL = {"USD": "$", "EUR": "€", "GBP": "£", "BDT": "BDT "}
CENT = Decimal("0.01")
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def q(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class Invoice:
    """Canonical (label) values plus the extras a layout needs to print them."""

    invoice_number: str
    invoice_date: date
    supplier_name: str
    customer_name: str | None
    currency: str
    tax_rate: Decimal
    line_items: list[dict[str, str]]
    subtotal: Decimal
    tax: Decimal
    total: Decimal
    seeded_issues: list[str] = field(default_factory=list)

    def label(self, page_start: int, page_end: int) -> dict[str, Any]:
        return {
            "page_start": page_start, "page_end": page_end,
            "fields": {
                "invoice_number": self.invoice_number, "invoice_date": self.invoice_date.isoformat(),
                "supplier_name": self.supplier_name, "customer_name": self.customer_name,
                "subtotal": str(self.subtotal), "tax": str(self.tax), "total": str(self.total),
                "currency": self.currency,
            },
            "line_items": [dict(li) for li in self.line_items],
            "seeded_issues": list(self.seeded_issues),
        }


class InvoiceFactory:
    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self._numbers: set[str] = set()

    def _number(self) -> str:
        r = self.rng
        while True:
            n = r.randint(10, 99999)
            num = r.choice([f"INV-2026-{n:05d}", f"A-{n + 10000}", f"SI{n:06d}", f"2026/{n:05d}", f"INV{n:05d}"])
            if num not in self._numbers:
                self._numbers.add(num)
                return num

    def new(self, *, supplier: str | None = None, currency: str | None = None, max_lines: int = 6) -> Invoice:
        r = self.rng
        items = []
        for _ in range(r.randint(1, max_lines)):
            qty = Decimal(r.choice([1, 1, 2, 3, 4, 5, 6, 10, 12, 24])) if r.random() > 0.15 else Decimal("2.5")
            price = Decimal(r.randint(150, 250000)) / 100
            items.append({"description": r.choice(PRODUCTS), "quantity": _num(qty), "unit_price": str(price),
                          "amount": str(q(qty * price))})
        subtotal = sum((Decimal(i["amount"]) for i in items), Decimal(0))
        rate = r.choice(TAX_RATES)
        tax = q(subtotal * rate)
        return Invoice(
            invoice_number=self._number(), invoice_date=date(2026, r.randint(1, 11), r.randint(1, 28)),
            supplier_name=supplier or r.choice(SUPPLIERS), customer_name=r.choice(CUSTOMERS),
            currency=currency or r.choice(CURRENCIES), tax_rate=rate, line_items=items,
            subtotal=subtotal, tax=tax, total=subtotal + tax,
        )


def seed_issue(inv: Invoice, code: str, rng: random.Random) -> None:
    """Introduce a deliberate, detectable defect and record it on the invoice."""
    if code == "TOTAL_MISMATCH":
        inv.total = inv.total + max(Decimal("10.00"), q(inv.total * Decimal("0.05")))
    elif code == "SUBTOTAL_LINE_MISMATCH":
        inv.subtotal = inv.subtotal + max(Decimal("15.00"), q(inv.subtotal * Decimal("0.08")))
        inv.tax = q(inv.subtotal * inv.tax_rate)
        inv.total = inv.subtotal + inv.tax
    elif code == "MISSING_FIELD":
        inv.customer_name = None
    inv.seeded_issues.append(code)


def _num(d: Decimal) -> str:
    s = format(d, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


# ------------------------------------------------------------------ display formatting

def money(v: Decimal, currency: str, style: str) -> str:
    """style: plain ("1,234.56"), symbol ("$1,234.56"), code ("1,234.56 USD"), euro ("1.234,56 €")."""
    s = f"{v:,.2f}"
    if style == "euro":
        s = s.replace(",", "§").replace(".", ",").replace("§", ".")
        return f"{s} {SYMBOL.get(currency, currency).strip()}"
    if style == "symbol":
        return f"{SYMBOL[currency]}{s}"
    if style == "code":
        return f"{s} {currency}"
    return s


def show_date(d: date, style: str) -> str:
    if style == "iso":
        return d.isoformat()
    if style == "long":
        return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"
    if style == "short":
        return f"{d.day} {MONTHS[d.month - 1][:3]} {d.year}"
    if style == "dmy" and d.day > 12:  # only unambiguous day-first dates
        return d.strftime("%d/%m/%Y")
    return f"{d.day} {MONTHS[d.month - 1][:3]} {d.year}"


# ------------------------------------------------------------------ PDF layouts

PAGE_W, PAGE_H = 595, 842
Block = tuple[float, float, str, float]  # x, y, text, fontsize


def layout_classic(inv: Invoice, rng: random.Random) -> list[Block]:
    style = "euro" if inv.currency == "EUR" and rng.random() < 0.5 else "plain"
    out: list[Block] = [(50, 60, "INVOICE", 20)]
    y = 95
    rows = [f"Invoice No: {inv.invoice_number}", f"Invoice Date: {show_date(inv.invoice_date, rng.choice(['iso', 'dmy', 'long']))}",
            f"From: {inv.supplier_name}"]
    if inv.customer_name:
        rows.append(f"Bill To: {inv.customer_name}")
    for t in rows:
        out.append((50, y, t, 11))
        y += 17
    y += 14
    out.append((50, y, "Description    Qty    Unit Price    Amount", 10))
    y += 16
    for li in inv.line_items:
        out.append((50, y, f"{li['description']}    {li['quantity']}    {money(Decimal(li['unit_price']), inv.currency, style)}"
                           f"    {money(Decimal(li['amount']), inv.currency, style)}", 10))
        y += 15
    y += 14
    pct = _num(inv.tax_rate * 100)
    for t in (f"Subtotal: {money(inv.subtotal, inv.currency, style)}", f"Tax ({pct}%): {money(inv.tax, inv.currency, style)}",
              f"Total: {money(inv.total, inv.currency, 'code' if style == 'plain' else style)}",
              f"Currency: {inv.currency}"):
        out.append((50, y, t, 11))
        y += 17
    return out


def layout_modern(inv: Invoice, rng: random.Random) -> list[Block]:
    """Two columns, no 'From:' label, real table columns, symbol currency: harder for rule-based parsing."""
    style = "euro" if inv.currency == "EUR" else ("symbol" if inv.currency != "BDT" else "code")
    out: list[Block] = [(50, 60, inv.supplier_name, 16), (50, 78, "12 Market Street, Suite 4", 9),
                        (360, 60, "TAX INVOICE", 16), (360, 82, f"Invoice # {inv.invoice_number}", 10),
                        (360, 97, f"Date issued {show_date(inv.invoice_date, rng.choice(['long', 'short']))}", 10),
                        (360, 112, f"Payment terms Net {rng.choice([14, 30, 45])}", 10)]
    if inv.customer_name:
        out += [(50, 120, "Billed to", 9), (50, 134, inv.customer_name, 11)]
    y = 180
    for x, h in ((50, "Item"), (330, "Qty"), (390, "Rate"), (480, "Line total")):
        out.append((x, y, h, 9))
    y += 16
    for li in inv.line_items:
        out += [(50, y, li["description"], 10), (330, y, li["quantity"], 10),
                (390, y, money(Decimal(li["unit_price"]), inv.currency, style), 10),
                (480, y, money(Decimal(li["amount"]), inv.currency, style), 10)]
        y += 15
    y += 20
    pct = _num(inv.tax_rate * 100)
    for lbl, v in (("Net amount", inv.subtotal), (f"VAT {pct}%", inv.tax), ("Amount due", inv.total)):
        out += [(360, y, lbl, 11), (480, y, money(v, inv.currency, style), 11)]
        y += 17
    return out


def layout_receipt(inv: Invoice, rng: random.Random) -> list[Block]:
    style = "euro" if inv.currency == "EUR" else "plain"
    x = 170
    out: list[Block] = [(x, 60, inv.supplier_name.upper(), 13), (x, 80, "Receipt / Tax Invoice", 10),
                        (x, 96, f"Invoice no. {inv.invoice_number}", 10),
                        (x, 111, f"Date: {show_date(inv.invoice_date, rng.choice(['iso', 'short', 'dmy']))}", 10)]
    y = 126
    if inv.customer_name:
        out.append((x, y, f"Customer: {inv.customer_name}", 10))
        y += 15
    y += 10
    for li in inv.line_items:
        out.append((x, y, f"{li['quantity']} x {li['description']} @ {money(Decimal(li['unit_price']), inv.currency, style)}", 9))
        out.append((x + 200, y + 11, money(Decimal(li["amount"]), inv.currency, style), 9))
        y += 26
    y += 8
    for lbl, v in (("SUBTOTAL", inv.subtotal), (f"VAT {_num(inv.tax_rate * 100)}%", inv.tax)):
        out.append((x, y, f"{lbl}   {money(v, inv.currency, style)}", 10))
        y += 15
    out.append((x, y, f"TOTAL {inv.currency} {money(inv.total, inv.currency, style)}", 12))
    return out


LAYOUTS = {"classic": layout_classic, "modern": layout_modern, "receipt": layout_receipt}

CONTINUATION = ("Terms and conditions\nPayment is due within 30 days of the issue date.\n"
                "Late payments incur interest of 1.5% per month.\nGoods remain our property until paid in full.\n"
                "Page {n}")


_FONT = pymupdf.Font("helv")


def draw_page(doc: pymupdf.Document, blocks: list[Block]) -> None:
    """TextWriter keeps full Unicode (insert_text's Latin-1 encoding turns '€' into '·')."""
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    tw = pymupdf.TextWriter(page.rect)
    for x, y, text, size in blocks:
        tw.append((x, y), text, font=_FONT, fontsize=size)
    tw.write_text(page)


def draw_continuation(doc: pymupdf.Document, n: int) -> None:
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    page.insert_text((50, 60), CONTINUATION.format(n=n), fontsize=10, fontname="helv")


# ------------------------------------------------------------------ degradation (scans and photos)

def rasterize(page: pymupdf.Page, dpi: int) -> Image.Image:
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def degrade(img: Image.Image, rng: random.Random, *, noise: float, blur: float, rotate: float,
            shading: bool = False) -> Image.Image:
    if rotate:
        img = img.rotate(rotate, expand=False, fillcolor=255, resample=Image.Resampling.BICUBIC)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    arr = np.asarray(img, dtype=np.float32)
    np_rng = np.random.default_rng(rng.randint(0, 2**31))
    if shading:  # uneven phone-camera lighting
        h, w = arr.shape
        grad = np.linspace(1.0, rng.uniform(0.72, 0.88), w, dtype=np.float32)[None, :].repeat(h, 0)
        arr = arr * grad
    if noise:
        arr = arr + np_rng.normal(0, 255 * noise, arr.shape)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def image_bytes(img: Image.Image, fmt: str, quality: int = 85) -> bytes:
    buf = io.BytesIO()
    if fmt == "JPEG":
        img.convert("L").save(buf, "JPEG", quality=quality)
    else:
        img.save(buf, fmt)
    return buf.getvalue()
