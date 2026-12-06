import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { FindingsTable } from "../src/components/FindingsTable";
import type { Finding } from "../src/lib/api";

const f = (kind: Finding["kind"], n: string, field: string | null = null, l: string | null = null, r: string | null = null): Finding =>
  ({ kind, invoice_number: n, left_invoice_id: null, right_invoice_id: null, field, left_value: l, right_value: r });

const findings = [f("matched", "INV-1"), f("field_mismatch", "INV-2", "total", "115.00", "165.00"), f("missing_in_right", "INV-3")];
const summary = { matched: 1, field_mismatch: 1, missing_in_right: 1, missing_in_left: 0, duplicate_in_left: 0, duplicate_in_right: 0 };

describe("FindingsTable", () => {
  it("shows problems first and hides matches until asked", () => {
    render(<FindingsTable findings={findings} summary={summary} />);
    const rows = screen.getAllByRole("row").slice(1).map((r) => r.textContent);
    expect(rows[0]).toContain("INV-2");
    expect(rows[0]).toContain("115.00");
    expect(rows[0]).toContain("165.00");
    expect(rows.join()).toContain("INV-3");
    expect(rows.join()).not.toContain("INV-1");
  });

  it("filters by kind from the summary chips", () => {
    render(<FindingsTable findings={findings} summary={summary} />);
    fireEvent.click(screen.getByTestId("summary-matched"));
    const rows = screen.getAllByRole("row").slice(1).map((r) => r.textContent);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toContain("INV-1");
    expect(screen.getByTestId("summary-matched")).toHaveAttribute("aria-pressed", "true");
  });

  it("says plainly when the two sides agree", () => {
    render(<FindingsTable findings={[f("matched", "INV-1")]} summary={{ ...summary, field_mismatch: 0, missing_in_right: 0 }} />);
    expect(screen.getByText(/every invoice matched/i)).toBeInTheDocument();
  });
});
