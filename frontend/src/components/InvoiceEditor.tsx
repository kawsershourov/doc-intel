"use client";

import { useMemo, useState } from "react";

import { FIELD_NAMES, type CorrectionBody, type FieldName, type Invoice } from "../lib/api";
import { formatMoney } from "../lib/format";
import { ConfidenceChip } from "./ConfidenceChip";
import { IssueList } from "./IssueList";

const LABELS: Record<FieldName, string> = {
  invoice_number: "Invoice number", invoice_date: "Invoice date", supplier_name: "Supplier", customer_name: "Customer",
  subtotal: "Subtotal", tax: "Tax", total: "Total", currency: "Currency",
};
const NUMERIC = new Set<FieldName>(["subtotal", "tax", "total"]);

type Line = { description: string; quantity: string; unit_price: string; amount: string };
const LINE_COLS: { key: keyof Line; label: string; numeric: boolean }[] = [
  { key: "description", label: "Description", numeric: false },
  { key: "quantity", label: "Quantity", numeric: true },
  { key: "unit_price", label: "Unit price", numeric: true },
  { key: "amount", label: "Amount", numeric: true },
];

interface Props {
  invoice: Invoice;
  onSave: (body: CorrectionBody) => void | Promise<unknown>;
  saving?: boolean;
  error?: string | null;
}

function initialFields(inv: Invoice): Record<FieldName, string> {
  return Object.fromEntries(FIELD_NAMES.map((f) => [f, inv.fields[f]?.value ?? ""])) as Record<FieldName, string>;
}

/** "4.0000" → "4", "2.5000" → "2.5": quantities are stored with 4 decimals but read better without padding. */
const trimZeros = (s: string | null) => (s && s.includes(".") ? s.replace(/\.?0+$/, "") : s ?? "");

function initialLines(inv: Invoice): Line[] {
  return inv.line_items.map((li) => ({
    description: li.description ?? "", quantity: trimZeros(li.quantity), unit_price: li.unit_price ?? "", amount: li.amount ?? "",
  }));
}

const orNull = (s: string) => (s.trim() === "" ? null : s.trim());

export function InvoiceEditor({ invoice, onSave, saving = false, error }: Props) {
  const original = useMemo(() => initialFields(invoice), [invoice]);
  const originalLines = useMemo(() => initialLines(invoice), [invoice]);
  const [values, setValues] = useState(original);
  const [lines, setLines] = useState(originalLines);

  const changedFields = FIELD_NAMES.filter((f) => values[f].trim() !== original[f].trim());
  const linesChanged = JSON.stringify(lines) !== JSON.stringify(originalLines);
  const dirty = changedFields.length > 0 || linesChanged;
  const hasErrors = invoice.issues.some((i) => i.severity === "error");

  function body(approve: boolean): CorrectionBody {
    const b: CorrectionBody = {};
    if (changedFields.length) {
      b.fields = Object.fromEntries(changedFields.map((f) => [f, orNull(values[f])]));
    }
    if (linesChanged) {
      b.line_items = lines.map((l) => ({
        description: orNull(l.description), quantity: orNull(l.quantity), unit_price: orNull(l.unit_price), amount: orNull(l.amount),
      }));
    }
    if (approve) b.approve = true;
    return b;
  }

  const setLine = (i: number, key: keyof Line, v: string) =>
    setLines((ls) => ls.map((l, j) => (j === i ? { ...l, [key]: v } : l)));

  const status =
    invoice.review_status === "approved" ? { text: "Approved", cls: "text-done" }
    : invoice.needs_review ? { text: "Needs review", cls: "text-review" }
    : invoice.review_status === "corrected" ? { text: "Corrected", cls: "text-carbon" }
    : { text: "Checked", cls: "text-done" };

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (dirty) onSave(body(false));
      }}
      className="space-y-5"
    >
      <header className="flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <h3 className="text-xl font-semibold tracking-tight">{invoice.invoice_number ?? "Invoice without a number"}</h3>
          <p className="text-sm text-ink-soft">
            {invoice.page_start === invoice.page_end ? `Page ${invoice.page_start}` : `Pages ${invoice.page_start}–${invoice.page_end}`}
            , read by {invoice.source}. <span className={`font-semibold ${status.cls}`}>{status.text}</span>
          </p>
        </div>
        <p className="text-2xl font-semibold tracking-tight">{formatMoney(invoice.total, invoice.currency)}</p>
      </header>

      <IssueList issues={invoice.issues} />

      <div className="grid grid-cols-1 gap-x-5 gap-y-3 sm:grid-cols-2">
        {FIELD_NAMES.map((f) => {
          const id = `${invoice.id}-${f}`;
          const changed = values[f].trim() !== original[f].trim();
          return (
            <div key={f}>
              <div className="mb-1 flex items-center justify-between gap-2">
                <label htmlFor={id} className="text-xs font-medium text-ink-soft">{LABELS[f]}</label>
                <ConfidenceChip name={f} field={invoice.fields[f]} />
              </div>
              <input
                id={id}
                value={values[f]}
                inputMode={NUMERIC.has(f) ? "decimal" : undefined}
                placeholder={f === "invoice_date" ? "YYYY-MM-DD" : undefined}
                onChange={(e) => setValues((v) => ({ ...v, [f]: e.target.value }))}
                className={`w-full rounded border bg-sheet px-2.5 py-1.5 ${NUMERIC.has(f) ? "text-right" : ""} ${
                  changed ? "border-carbon bg-carbon-wash/40" : "border-rule-strong"
                }`}
              />
            </div>
          );
        })}
      </div>

      <div>
        <h4 className="mb-2 text-sm font-semibold">Line items</h4>
        <div className="relative overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-xs text-ink-faint">
              <tr>
                {LINE_COLS.map((c) => (
                  <th key={c.key} scope="col" className={`pb-1 font-medium ${c.numeric ? "text-right" : "text-left"}`}>{c.label}</th>
                ))}
                <th scope="col"><span className="sr-only">Remove</span></th>
              </tr>
            </thead>
            <tbody>
              {lines.map((l, i) => (
                <tr key={i}>
                  {LINE_COLS.map((c) => (
                    <td key={c.key} className="py-0.5 pr-1.5">
                      <input
                        aria-label={`${c.label}, line ${i + 1}`}
                        value={l[c.key]}
                        onChange={(e) => setLine(i, c.key, e.target.value)}
                        className={`w-full rounded border border-rule bg-sheet px-2 py-1 ${c.numeric ? "text-right" : ""}`}
                      />
                    </td>
                  ))}
                  <td className="w-8 text-center">
                    <button
                      type="button"
                      aria-label={`Remove line ${i + 1}`}
                      onClick={() => setLines((ls) => ls.filter((_, j) => j !== i))}
                      className="rounded px-1.5 text-ink-faint hover:text-failed"
                    >
                      ×
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!lines.length && <p className="text-sm text-ink-faint">No line items were found on this invoice.</p>}
        <button
          type="button"
          onClick={() => setLines((ls) => [...ls, { description: "", quantity: "", unit_price: "", amount: "" }])}
          className="mt-2 text-sm font-medium text-carbon hover:underline"
        >
          Add line
        </button>
      </div>

      {error && <p role="alert" className="text-sm text-failed">{error}</p>}

      <div className="flex flex-wrap items-center gap-3 border-t border-rule pt-4">
        <button
          type="submit"
          disabled={!dirty || saving}
          className="rounded bg-carbon px-4 py-1.5 font-medium text-white hover:bg-carbon-deep disabled:cursor-not-allowed disabled:bg-rule-strong"
        >
          Save changes
        </button>
        <button
          type="button"
          disabled={saving || invoice.review_status === "approved" && !dirty}
          onClick={() => onSave(body(true))}
          className="rounded border border-done px-4 py-1.5 font-medium text-done hover:bg-done/10 disabled:opacity-50"
        >
          Approve
        </button>
        {dirty && (
          <button type="button" onClick={() => { setValues(original); setLines(originalLines); }}
            className="text-sm text-ink-soft hover:text-ink">
            Discard edits
          </button>
        )}
        {hasErrors && !dirty && (
          <span className="text-sm text-ink-faint">Approval stays pending while errors remain. Fix the values, then save.</span>
        )}
      </div>
    </form>
  );
}
