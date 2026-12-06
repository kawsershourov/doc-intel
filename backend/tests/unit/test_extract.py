import json
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.config import Settings
from app.extraction.extract import extract_invoice
from app.extraction.grounding import ground
from app.extraction.prompts import LLM_JSON_SCHEMA, SYSTEM_PROMPT, build_user_prompt, from_llm_json
from app.extraction.providers.anthropic_provider import AnthropicProvider
from app.extraction.providers.base import ProviderError, get_provider
from app.extraction.providers.heuristic import HeuristicProvider, extract_heuristic
from app.extraction.providers.openai_provider import OpenAIProvider
from app.extraction.schema import FieldValue, InvoiceExtraction, LineItem
from app.processing.types import ProcessingError
from tests.fixtures.factory import SAMPLE_INVOICE, invoice_lines
from tests.fixtures.fakes import FakeProvider

SOURCE = "\n".join(invoice_lines(SAMPLE_INVOICE))


def _wire(**overrides) -> dict:
    def fv(v, ev=None, c=0.95):
        return {"value": v, "confidence": c, "evidence": ev if ev is not None else v}

    data = {
        "invoice_number": fv("INV-2026-0042"), "invoice_date": fv("2026-03-05"),
        "supplier_name": fv("Acme Supplies Ltd"), "customer_name": fv("Globex Corporation"),
        "subtotal": fv("150.00"), "tax": fv("22.50"), "total": fv("172.50", "Total: 172.50 USD"),
        "currency": fv("USD"),
        "line_items": [{"description": "Steel Widget", "quantity": "2", "unit_price": "50.00", "amount": "100.00"}],
    }
    data.update(overrides)
    return data


def test_system_prompt_forbids_guessing():
    assert "Return null for any field not explicitly present" in SYSTEM_PROMPT
    assert "Never infer, compute or guess values" in SYSTEM_PROMPT


def test_build_user_prompt_truncates_long_text_keeping_head_and_tail():
    text = "HEAD" + "x" * 100_000 + "TAIL"
    p = build_user_prompt(text)
    assert "HEAD" in p and "TAIL" in p and len(p) < 70_000


def test_from_llm_json_parses_locale_values():
    inv = from_llm_json(_wire(total={"value": "1.234,56", "confidence": 1.5, "evidence": "1.234,56"},
                              invoice_date={"value": "not a date", "confidence": 0.9, "evidence": "x"}))
    assert inv.total.value == Decimal("1234.56")
    assert inv.total.confidence == 1.0  # clamped
    assert inv.invoice_date.value is None and inv.invoice_date.confidence == 0.0
    assert inv.line_items[0].amount == Decimal("100.00")


def test_llm_schema_is_strict():
    assert LLM_JSON_SCHEMA["additionalProperties"] is False
    assert set(LLM_JSON_SCHEMA["required"]) >= {"invoice_number", "total", "line_items"}


def test_hallucinated_value_is_nulled():
    ext = from_llm_json(_wire(supplier_name={"value": "Initech Corp", "confidence": 0.9, "evidence": "Initech Corp"}))
    grounded, ungrounded = ground(ext, SOURCE)
    assert grounded.supplier_name.value is None
    assert grounded.supplier_name.confidence == 0.0
    assert "supplier_name" in ungrounded


def test_grounded_values_kept():
    grounded, ungrounded = ground(from_llm_json(_wire()), SOURCE)
    assert ungrounded == []
    assert grounded.invoice_number.value == "INV-2026-0042"
    assert grounded.total.value == Decimal("172.50")
    assert grounded.invoice_date.value == date(2026, 3, 5)


def test_money_value_not_in_source_is_nulled():
    grounded, ungrounded = ground(from_llm_json(_wire(total={"value": "999.99", "confidence": 0.9,
                                                             "evidence": "Total: 172.50 USD"})), SOURCE)
    assert grounded.total.value is None and "total" in ungrounded


def test_money_evidence_format_variant_kept():
    source = "INVOICE\nInvoice No: X-100\nTotal: 1.234,56 EUR"
    ext = InvoiceExtraction(total=FieldValue(value=Decimal("1234.56"), confidence=0.9, evidence="1.234,56 EUR"))
    grounded, ungrounded = ground(ext, source)
    assert grounded.total.value == Decimal("1234.56")
    assert ungrounded == []


def test_currency_from_symbol_is_grounded():
    ext = InvoiceExtraction(currency=FieldValue(value="EUR", confidence=0.8, evidence="€"))
    grounded, ungrounded = ground(ext, "Total: € 99,90")
    assert grounded.currency.value == "EUR" and ungrounded == []


def test_ungrounded_line_items_dropped():
    ext = InvoiceExtraction(line_items=[LineItem(description="Steel Widget", amount=Decimal("100.00")),
                                        LineItem(description="Invented Gadget", amount=Decimal("77.77"))])
    grounded, _ = ground(ext, SOURCE)
    assert [li.description for li in grounded.line_items] == ["Steel Widget"]


async def test_retry_then_success():
    fake = FakeProvider([ProviderError("timeout"), from_llm_json(_wire())])
    ext, ungrounded = await extract_invoice(SOURCE, fake, retries=2, backoff=0)
    assert fake.calls == 2
    assert ext.total.value == Decimal("172.50")


async def test_retries_exhausted_raises_extraction_failed():
    fake = FakeProvider([ProviderError("a"), ProviderError("b"), ProviderError("c")])
    with pytest.raises(ProcessingError) as e:
        await extract_invoice(SOURCE, fake, retries=2, backoff=0)
    assert e.value.code == "EXTRACTION_FAILED"
    assert fake.calls == 3


async def test_heuristic_through_extract_invoice_is_fully_grounded():
    ext, ungrounded = await extract_invoice(SOURCE, HeuristicProvider(), backoff=0)
    assert ungrounded == []
    assert ext.supplier_name.value == "Acme Supplies Ltd"


class _StubAnthropicMessages:
    def __init__(self, response):
        self.response = response
        self.kwargs = None

    async def create(self, **kwargs):
        self.kwargs = kwargs
        return self.response


def _anthropic_client(response):
    msgs = _StubAnthropicMessages(response)
    return SimpleNamespace(messages=msgs, beta=SimpleNamespace(messages=msgs)), msgs


async def test_anthropic_provider_parses_structured_output():
    resp = SimpleNamespace(stop_reason="end_turn",
                           content=[SimpleNamespace(type="text", text=json.dumps(_wire()))])
    client, msgs = _anthropic_client(resp)
    provider = AnthropicProvider(client=client)
    inv = await provider.extract(SOURCE)
    assert inv.invoice_number.value == "INV-2026-0042"
    assert msgs.kwargs["model"] == "claude-opus-5-5"
    assert msgs.kwargs["output_config"]["format"]["type"] == "json_schema"
    assert msgs.kwargs["fallbacks"] == "default"
    assert "tool_choice" not in msgs.kwargs


async def test_anthropic_provider_bad_json_is_retryable():
    resp = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="{not json")])
    client, _ = _anthropic_client(resp)
    with pytest.raises(ProviderError):
        await AnthropicProvider(client=client).extract(SOURCE)


async def test_anthropic_provider_refusal_fails_permanently():
    resp = SimpleNamespace(stop_reason="refusal", content=[], stop_details=None)
    client, _ = _anthropic_client(resp)
    with pytest.raises(ProcessingError) as e:
        await AnthropicProvider(client=client).extract(SOURCE)
    assert e.value.code == "EXTRACTION_FAILED"


async def test_openai_provider_parses_json():
    message = SimpleNamespace(content=json.dumps(_wire()), refusal=None)
    resp = SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")])
    captured = {}

    async def create(**kwargs):
        captured.update(kwargs)
        return resp

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    inv = await OpenAIProvider(model="gpt-test", client=client).extract(SOURCE)
    assert inv.total.value == Decimal("172.50")
    assert captured["response_format"]["type"] == "json_schema"
    assert captured["response_format"]["json_schema"]["strict"] is True


@pytest.mark.parametrize("name,cls", [("heuristic", HeuristicProvider), ("anthropic", AnthropicProvider),
                                      ("openai", OpenAIProvider)])
def test_get_provider_switch(name, cls):
    s = Settings(_env_file=None, llm_provider=name, anthropic_api_key="k", openai_api_key="k", llm_model="m")
    assert isinstance(get_provider(s), cls)


def test_heuristic_line_items_with_currency_symbols():
    text = ("Description Qty Unit Price Amount\n"
            "Courier delivery 1 160,39€ 160,39 €\n"
            "Toner cartridge black 2 $45.00 $90.00\n"
            "Freight 3 10.00 EUR 30.00 EUR\n"
            "Subtotal: 280,39 €\n")
    items = extract_heuristic(text).line_items
    assert [(li.description, str(li.amount)) for li in items] == [
        ("Courier delivery", "160.39"), ("Toner cartridge black", "90.00"), ("Freight", "30.00")]


@pytest.mark.parametrize("line,expected", [
    ("VAT 15%   1,045.08", "1045.08"),
    ("VAT 7.5% 294.12", "294.12"),
    ("Tax (10%): 16,04 €", "16.04"),
    ("GST 1,045.08", "1045.08"),
    ("Tax 20 %: 40.00", "40.00"),
])
def test_heuristic_tax_rate_is_not_part_of_the_amount(line, expected):
    assert str(extract_heuristic(f"Subtotal: 100.00\n{line}\n").tax.value) == expected


def test_heuristic_invoice_number_is_not_a_label_word():
    text = "INVOICE\nInvoice Number   Invoice Date\nINV-001   2026-01-01\nTotal: 10.00\n"
    assert extract_heuristic(text).invoice_number.value == "INV-001"
    assert extract_heuristic("INVOICE\nInvoice no. see attached\nTotal: 10.00\n").invoice_number.value is None
