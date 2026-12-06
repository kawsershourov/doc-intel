"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { search, type SearchMode, type SearchParams } from "../lib/api";
import { formatMoney } from "../lib/format";
import { highlight } from "../lib/highlight";

const MODES: { value: SearchMode; label: string; hint: string }[] = [
  { value: "keyword", label: "Keyword", hint: "Exact words and numbers" },
  { value: "semantic", label: "Semantic", hint: "Similar meaning, e.g. “office supplies”" },
  { value: "hybrid", label: "Hybrid", hint: "Both, ranked together" },
];

const input = "w-full rounded border border-rule-strong bg-sheet px-2.5 py-1.5";

export function SearchConsole() {
  const [mode, setMode] = useState<SearchMode>("hybrid");
  const [q, setQ] = useState("");
  const [filters, setFilters] = useState({ supplier: "", currency: "", date_from: "", date_to: "", min_total: "", max_total: "", review: "" });
  const [submitted, setSubmitted] = useState<SearchParams | null>(null);

  const results = useQuery({
    queryKey: ["search", submitted],
    queryFn: () => search(submitted!),
    enabled: submitted !== null,
  });

  const hasFilter = Object.values(filters).some(Boolean);

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!q.trim() && !hasFilter) return;
    const { review, ...rest } = filters;
    setSubmitted({ q: q.trim(), mode, ...rest, needs_review: review === "" ? undefined : review === "yes", limit: 20 });
  }

  const set = (k: keyof typeof filters) => (e: { target: { value: string } }) => setFilters((f) => ({ ...f, [k]: e.target.value }));

  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-semibold tracking-tight">Search</h1>

      <form role="search" onSubmit={onSubmit} className="space-y-4 rounded-md border border-rule bg-sheet p-5">
        <div className="flex flex-wrap gap-3">
          <label htmlFor="q" className="sr-only">Search invoices</label>
          <input id="q" type="search" value={q} onChange={(e) => setQ(e.target.value)} maxLength={500}
            placeholder="Invoice number, supplier, or what was bought" className={`${input} flex-1 text-lg`} />
          <button type="submit" disabled={!q.trim() && !hasFilter}
            className="rounded bg-carbon px-5 py-1.5 font-medium text-white hover:bg-carbon-deep disabled:bg-rule-strong">
            Search
          </button>
        </div>

        <fieldset className="flex flex-wrap gap-x-6 gap-y-2">
          <legend className="sr-only">Match by</legend>
          {MODES.map((m) => (
            <label key={m.value} className="flex items-center gap-2 text-sm">
              <input type="radio" name="mode" value={m.value} checked={mode === m.value} onChange={() => setMode(m.value)}
                className="accent-carbon" />
              <span className="font-medium">{m.label}</span>
              <span className="text-ink-faint">{m.hint}</span>
            </label>
          ))}
        </fieldset>

        <details open={hasFilter}>
          <summary className="cursor-pointer text-sm font-medium text-ink-soft hover:text-ink">Filters</summary>
          <div className="mt-3 grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <label className="text-xs text-ink-soft sm:col-span-2">Supplier
              <input value={filters.supplier} onChange={set("supplier")} className={input} /></label>
            <label className="text-xs text-ink-soft">Currency
              <input value={filters.currency} onChange={set("currency")} maxLength={3} placeholder="USD" className={`${input} uppercase`} /></label>
            <label className="text-xs text-ink-soft">Needs review
              <select value={filters.review} onChange={set("review")} className={input}>
                <option value="">Either</option><option value="yes">Yes</option><option value="no">No</option>
              </select></label>
            <label className="text-xs text-ink-soft">Dated from
              <input type="date" value={filters.date_from} onChange={set("date_from")} className={input} /></label>
            <label className="text-xs text-ink-soft">Dated to
              <input type="date" value={filters.date_to} onChange={set("date_to")} className={input} /></label>
            <label className="text-xs text-ink-soft">Total at least
              <input inputMode="decimal" value={filters.min_total} onChange={set("min_total")} className={`${input} text-right`} /></label>
            <label className="text-xs text-ink-soft">Total at most
              <input inputMode="decimal" value={filters.max_total} onChange={set("max_total")} className={`${input} text-right`} /></label>
          </div>
        </details>
      </form>

      {submitted === null ? (
        <p className="text-ink-soft">Search by invoice number, supplier or what was bought. Filters work on their own too.</p>
      ) : results.isError ? (
        <p role="alert" className="text-failed">The search did not run: {(results.error as Error).message}</p>
      ) : results.isPending ? (
        <p className="text-ink-faint">Searching…</p>
      ) : !results.data.items.length ? (
        <p className="text-ink-soft">No invoices match. Try fewer words, the Semantic mode, or wider filters.</p>
      ) : (
        <section aria-label="Results" className="space-y-2">
          <p className="text-sm text-ink-faint">
            {results.data.items.length} {results.data.items.length === 1 ? "invoice" : "invoices"}, ranked by {results.data.mode === "filter" ? "date" : `${results.data.mode} relevance`}
          </p>
          <ol className="divide-y divide-rule rounded-md border border-rule bg-sheet">
            {results.data.items.map((h) => (
              <li key={h.invoice_id} className="grid gap-1 px-5 py-3 sm:grid-cols-[1fr_auto]">
                <div>
                  <Link href={`/documents/${h.document_id}`} className="font-semibold hover:text-carbon hover:underline">
                    {h.invoice_number ?? "No number"}
                  </Link>
                  <span className="ml-2 text-ink-soft">{h.supplier_name ?? "Unknown supplier"}</span>
                  {h.needs_review && <span className="ml-2 text-xs font-semibold text-review">Needs review</span>}
                  <p className="mt-1 line-clamp-2 text-sm text-ink-soft">{highlight(h.snippet, submitted.q ?? "")}</p>
                  <p className="text-xs text-ink-faint">{h.filename}{h.invoice_date && `, dated ${h.invoice_date}`}</p>
                </div>
                <div className="text-right">
                  <p className="text-lg font-semibold">{formatMoney(h.total, h.currency)}</p>
                  <p className="text-xs text-ink-faint" title="Relevance score">score {h.score.toFixed(3)}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  );
}
