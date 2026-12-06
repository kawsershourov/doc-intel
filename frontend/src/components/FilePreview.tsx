"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";

import { fetchFileBlob, getPages, type DocumentSummary } from "../lib/api";
import { parseSheetText } from "../lib/sheet";

const BROWSER_VIEWABLE = new Set(["pdf", "png", "jpeg"]);

function SheetTable({ text }: { text: string }) {
  const sheet = parseSheetText(text);
  if (!sheet) return <pre className="whitespace-pre-wrap text-xs">{text}</pre>;
  return (
    <div className="overflow-auto">
      <table className="w-full text-xs">
        <caption className="pb-2 text-left text-sm font-semibold">{sheet.sheet}</caption>
        <thead>
          <tr className="border-b border-rule text-ink-faint">
            {sheet.columns.map((c) => <th key={c} scope="col" className="px-2 py-1 text-left font-medium">{c}</th>)}
          </tr>
        </thead>
        <tbody className="divide-y divide-rule">
          {sheet.rows.map((r, i) => (
            <tr key={i}>{sheet.columns.map((c) => <td key={c} className="whitespace-nowrap px-2 py-1">{r[c] ?? ""}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function FilePreview({ doc }: { doc: DocumentSummary }) {
  const viewable = BROWSER_VIEWABLE.has(doc.file_type);
  const isSheet = ["xlsx", "xls", "csv"].includes(doc.file_type);
  const [tab, setTab] = useState<"original" | "text">(viewable ? "original" : "text");
  const [pageNo, setPageNo] = useState(1);

  const blob = useQuery({ queryKey: ["file", doc.id], queryFn: () => fetchFileBlob(doc.id), enabled: viewable, staleTime: Infinity });
  const pages = useQuery({ queryKey: ["pages", doc.id, doc.status], queryFn: () => getPages(doc.id), enabled: doc.status === "completed" });

  const url = useMemo(() => (blob.data ? URL.createObjectURL(blob.data) : null), [blob.data]);
  useEffect(() => () => {
    if (url) URL.revokeObjectURL(url);
  }, [url]);

  const page = pages.data?.find((p) => p.page_no === pageNo) ?? pages.data?.[0];

  const tabCls = (t: string) =>
    `px-3 py-1.5 text-sm font-medium border-b-2 ${tab === t ? "border-carbon text-ink" : "border-transparent text-ink-soft hover:text-ink"}`;

  return (
    <div className="flex h-full flex-col rounded-md border border-rule bg-sheet">
      <div role="tablist" aria-label="Preview" className="flex gap-1 border-b border-rule px-3">
        {viewable && (
          <button role="tab" aria-selected={tab === "original"} className={tabCls("original")} onClick={() => setTab("original")}>
            Original
          </button>
        )}
        <button role="tab" aria-selected={tab === "text"} className={tabCls("text")} onClick={() => setTab("text")}>
          {isSheet ? "Sheets" : "Text by page"}
        </button>
      </div>
      <div role="tabpanel" className="min-h-[32rem] flex-1 overflow-auto p-3">
        {tab === "original" ? (
          blob.isError ? (
            <p className="text-sm text-failed">{(blob.error as Error).message}</p>
          ) : !url ? (
            <p className="text-sm text-ink-faint">Loading the original file…</p>
          ) : doc.file_type === "pdf" ? (
            <object data={url} type="application/pdf" className="h-[70vh] w-full" aria-label={doc.filename}>
              <p className="text-sm">This browser cannot show PDFs inline. Use the Text by page tab.</p>
            </object>
          ) : (
            // eslint-disable-next-line @next/next/no-img-element -- object URL of a private file, not an optimisable asset
            <img src={url} alt={`Original scan of ${doc.filename}`} className="mx-auto max-w-full" />
          )
        ) : doc.status !== "completed" ? (
          <p className="text-sm text-ink-faint">Text appears here once processing has finished.</p>
        ) : !pages.data?.length ? (
          <p className="text-sm text-ink-faint">{pages.isPending ? "Loading text…" : "No text was found in this file."}</p>
        ) : (
          <div className="space-y-3">
            {pages.data.length > 1 && (
              <label className="flex items-center gap-2 text-sm text-ink-soft">
                {isSheet ? "Sheet" : "Page"}
                <select value={page?.page_no} onChange={(e) => setPageNo(Number(e.target.value))}
                  className="rounded border border-rule-strong bg-sheet px-2 py-1">
                  {pages.data.map((p) => <option key={p.page_no} value={p.page_no}>{p.page_no}</option>)}
                </select>
                <span>of {pages.data.length}</span>
              </label>
            )}
            {page && (
              <>
                <p className="text-xs text-ink-faint">
                  {page.method === "ocr"
                    ? `Read with OCR${page.ocr_confidence !== null ? `, ${Math.round(page.ocr_confidence * 100)}% confidence` : ""}`
                    : page.method === "sheet" ? "Spreadsheet data" : "Embedded text layer"}
                </p>
                {page.method === "sheet" ? <SheetTable text={page.text} />
                  : <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed">{page.text || "(blank page)"}</pre>}
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
