from datetime import date
from decimal import Decimal

import pytest

from app.config import Settings
from app.extraction.money import detect_currency, parse_date, parse_money
from app.extraction.providers.base import get_provider
from app.extraction.providers.heuristic import HeuristicProvider
from app.extraction.schema import FIELDS, REQUIRED_FIELDS, InvoiceExtraction
from tests.fixtures.factory import SAMPLE_INVOICE, invoice_lines


@pytest.mark.parametrize(
    "raw,expected",
    [("1,234.56", Decimal("1234.56")), ("1.234,56", Decimal("1234.56")), ("€ 99,90", Decimal("99.90")),
     ("(12.00)", Decimal("-12.00")), ("USD 1 000.00", Decimal("1000.00")), ("abc", None), (None, None),
     (1234.5, Decimal("1234.50")), ("$1,234", Decimal(1234)), ("-5.5", Decimal("-5.50")),
     ("1,234,567.89", Decimal("1234567.89")), ("1.234.567,89", Decimal("1234567.89"))],
)
def test_parse_money_formats(raw, expected):
    assert parse_money(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("VAT 15% 1,045.08", Decimal("1045.08")),       # a rate is not part of the amount
    ("Tax (15%): 1,523.04", Decimal("1523.04")),
    ("1 234 567,89 €", Decimal("1234567.89")),      # space thousands separators are one number
    ("Total: 11,676.66 USD", Decimal("11676.66")),
    ("-$1,000.00", Decimal("-1000.00")),
    ("1,000.00-", Decimal("-1000.00")),
    ("USD -250.00", Decimal("-250.00")),
    ("Net-due 500.00", Decimal("500.00")),          # a hyphen in a label is not a minus sign
    ("INV-2026 1,000.00", None),                    # two numbers: refuse to guess, never glue them
    ("Total (3 items): 500.00", None),
    ("15 1,045.08", None),
])
def test_parse_money_reads_one_number_only(raw, expected):
    assert parse_money(raw) == expected


@pytest.mark.parametrize("text,code", [("Total 5 USD", "USD"), ("€ 10", "EUR"), ("£3", "GBP"),
                                        ("৳ 500", "BDT"), ("no money here", None), ("Amount: 10 eur", "EUR")])
def test_detect_currency(text, code):
    assert detect_currency(text) == code


@pytest.mark.parametrize("raw,expected", [("2026-03-05", date(2026, 3, 5)), ("05/03/2026", date(2026, 5, 3)),
                                          ("25/03/2026", date(2026, 3, 25)), ("March 5, 2026", date(2026, 3, 5)),
                                          ("5 Mar 2026", date(2026, 3, 5)), ("not a date", None), (None, None)])
def test_parse_date_formats(raw, expected):
    assert parse_date(raw) == expected


def test_schema_defaults_are_empty():
    inv = InvoiceExtraction()
    assert all(getattr(inv, f).value is None for f in FIELDS)
    assert inv.line_items == []
    assert set(REQUIRED_FIELDS) <= set(FIELDS)
    assert inv.flat()["total"] is None


async def test_heuristic_extracts_sample():
    text = "\n".join(invoice_lines(SAMPLE_INVOICE))
    inv = await HeuristicProvider().extract(text)
    assert inv.invoice_number.value == "INV-2026-0042"
    assert inv.invoice_date.value == date(2026, 3, 5)
    assert inv.supplier_name.value == "Acme Supplies Ltd"
    assert inv.customer_name.value == "Globex Corporation"
    assert inv.subtotal.value == Decimal("150.00")
    assert inv.tax.value == Decimal("22.50")
    assert inv.total.value == Decimal("172.50")
    assert inv.currency.value == "USD"
    assert len(inv.line_items) == 2
    assert inv.line_items[0].amount == Decimal("100.00")
    assert inv.total.evidence and "172.50" in inv.total.evidence


async def test_heuristic_missing_fields_are_null():
    data = {k: v for k, v in SAMPLE_INVOICE.items() if k != "customer_name"}
    inv = await HeuristicProvider().extract("\n".join(invoice_lines(data)))
    assert inv.customer_name.value is None
    assert inv.customer_name.confidence == 0.0


def test_get_provider_heuristic():
    assert get_provider(Settings(_env_file=None, llm_provider="heuristic")).name == "heuristic"


@pytest.mark.parametrize("raw,expected", [
    ("Total - 1,150.00", Decimal("1150.00")),            # a dash between label and amount is not a minus
    ("Balance Due - $1,150.00", Decimal("1150.00")),
    ("€ 1.234,-", Decimal("1234.00")),                    # German ",-" means no cents
    ("12,--", Decimal("12.00")),
    ("2,5", Decimal("2.50")),                             # one decimal digit after a comma is a decimal
    ("−1,150.00", Decimal("-1150.00")),              # Unicode minus sign
    ("- 5.00", Decimal("-5.00")),                         # a lone leading minus is still a sign
    ("-$1,000.00", Decimal("-1000.00")),
    ("USD -250.00", Decimal("-250.00")),
    ("1,000.00-", Decimal("-1000.00")),
    ("15.00 115.00", None),                               # two amounts, never one
])
def test_parse_money_signs_and_grouping(raw, expected):
    assert parse_money(raw) == expected
