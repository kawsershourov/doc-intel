"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { listReview } from "../lib/api";
import { formatMoney } from "../lib/format";

export function ReviewQueue() {
  const q = useQuery({ queryKey: ["review"], queryFn: () => listReview() });
  return (
    <div className="space-y-4">
      <h1 className="text-3xl font-semibold tracking-tight">Review</h1>
      <p className="max-w-2xl text-ink-soft">
        These invoices failed a check or were read with low confidence. Open one to compare it with the original,
        correct what is wrong, then approve it.
      </p>
      {q.isError ? (
        <p role="alert" className="text-failed">The review queue could not be loaded: {(q.error as Error).message}</p>
      ) : q.isPending ? (
        <p className="text-ink-faint">Loading…</p>
      ) : !q.data.items.length ? (
        <p className="rounded-md border border-rule bg-sheet px-6 py-10 text-center text-ink-soft">
          Nothing to review. New invoices that need a person will show up here.
        </p>
      ) : (
        <div className="relative overflow-x-auto rounded-md border border-rule bg-sheet">
          <table className="w-full text-left">
            <caption className="sr-only">Invoices waiting for review</caption>
            <thead className="border-b border-rule text-xs text-ink-faint">
              <tr>
                <th scope="col" className="px-4 py-2.5 font-medium">Invoice</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Supplier</th>
                <th scope="col" className="px-4 py-2.5 text-right font-medium">Total</th>
                <th scope="col" className="px-4 py-2.5 font-medium">What needs attention</th>
                <th scope="col" className="px-4 py-2.5 font-medium">File</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-rule">
              {q.data.items.map((inv) => {
                const errors = inv.issues.filter((i) => i.severity === "error");
                const first = errors[0] ?? inv.issues[0];
                return (
                  <tr key={inv.id} className="hover:bg-paper/60">
                    <td className="px-4 py-3">
                      <Link href={`/documents/${inv.document_id}`} className="font-medium hover:text-carbon hover:underline">
                        {inv.invoice_number ?? "No number"}
                      </Link>
                    </td>
                    <td className="px-4 py-3">{inv.supplier_name ?? <span className="text-ink-faint">Not found</span>}</td>
                    <td className="px-4 py-3 text-right font-medium">{formatMoney(inv.total, inv.currency)}</td>
                    <td className="px-4 py-3 text-sm">
                      {first && <span className={first.severity === "error" ? "text-failed" : "text-review"}>{first.message}</span>}
                      {inv.issues.length > 1 && <span className="text-ink-faint"> and {inv.issues.length - 1} more</span>}
                    </td>
                    <td className="px-4 py-3 text-sm text-ink-soft">{inv.filename}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {q.data.total > q.data.items.length && (
            <p className="border-t border-rule px-4 py-2 text-sm text-ink-faint">
              Showing {q.data.items.length} of {q.data.total}.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
