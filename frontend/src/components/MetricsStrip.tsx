import type { Metrics } from "../lib/api";
import { percent } from "../lib/format";

function Figure({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className="py-3 sm:px-5 sm:first:pl-0">
      <dt className="text-xs text-ink-faint">{label}</dt>
      <dd className={`text-2xl font-semibold tracking-tight ${tone ?? "text-ink"}`}>{value}</dd>
    </div>
  );
}

export function MetricsStrip({ metrics }: { metrics?: Metrics }) {
  const d = metrics?.documents;
  const inflight = (d?.by_status.queued ?? 0) + (d?.by_status.processing ?? 0);
  const ms = metrics ? Object.values(metrics.stage_avg_ms).reduce((a, b) => a + b, 0) : null;
  const n = (x: number | undefined) => (x === undefined ? "—" : x.toLocaleString("en-US"));
  return (
    <dl className="grid grid-cols-2 gap-x-4 sm:flex sm:flex-wrap sm:divide-x sm:divide-rule" aria-label="Processing summary">
      <Figure label="Documents" value={n(d?.total)} />
      <Figure label="In progress" value={n(metrics ? inflight : undefined)} tone={inflight ? "text-carbon" : undefined} />
      <Figure label="Invoices extracted" value={n(metrics?.invoices.total)} />
      <Figure label="Waiting for review" value={n(metrics?.invoices.needs_review)}
        tone={metrics?.invoices.needs_review ? "text-review" : undefined} />
      <Figure label="Processed successfully" value={percent(d?.success_rate)} />
      <Figure label="Average time per document" value={ms === null ? "—" : ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`} />
    </dl>
  );
}
