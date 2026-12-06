import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { IssueList } from "../src/components/IssueList";
import type { Issue } from "../src/lib/api";

const issue = (code: string, field: string | null, severity: Issue["severity"] = "warning"): Issue =>
  ({ id: `${code}-${field}`, code, severity, field, message: `${code} on ${field}` });

describe("IssueList", () => {
  it("folds low-confidence warnings into one line naming the fields", () => {
    render(<IssueList issues={[issue("LOW_CONFIDENCE", "total"), issue("LOW_CONFIDENCE", "invoice_date"),
      issue("TOTAL_MISMATCH", "total", "error")]} />);
    const items = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(items).toHaveLength(2);
    expect(items[0]).toMatch(/TOTAL_MISMATCH/);
    expect(items[1]).toMatch(/Low confidence for 2 fields: total, invoice date/);
  });

  it("reports a clean invoice", () => {
    render(<IssueList issues={[]} />);
    expect(screen.getByText("All checks passed.")).toBeInTheDocument();
  });
});
