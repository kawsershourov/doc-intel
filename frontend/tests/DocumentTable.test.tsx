import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DocumentTable } from "../src/components/DocumentTable";
import { StatusBadge } from "../src/components/StatusBadge";
import { doc } from "./fixtures";

describe("DocumentTable", () => {
  it("offers Reprocess only on failed rows and passes the id", () => {
    const failed = doc({ filename: "broken.pdf", status: "failed", error_code: "CORRUPT_FILE",
      error_message: "Unreadable PDF", invoice_count: 0, needs_review_count: 0 });
    const onReprocess = vi.fn();
    render(<DocumentTable documents={[doc(), failed]} onReprocess={onReprocess} />);
    const buttons = screen.getAllByRole("button", { name: /reprocess/i });
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0]);
    expect(onReprocess).toHaveBeenCalledWith(failed.id);
    const row = screen.getByRole("row", { name: /broken\.pdf/ });
    expect(within(row).getByText("CORRUPT_FILE")).toBeInTheDocument();
  });

  it("shows page progress while processing", () => {
    render(<DocumentTable documents={[doc({ status: "processing", page_count: 1000, processed_pages: 250,
      progress: 0.25 })]} onReprocess={() => {}} />);
    const bar = screen.getByRole("progressbar");
    expect(bar).toHaveAttribute("aria-valuenow", "25");
    expect(screen.getByText("250 / 1,000 pages")).toBeInTheDocument();
  });

  it("links each filename to its detail page", () => {
    const d = doc({ filename: "ledger.xlsx" });
    render(<DocumentTable documents={[d]} onReprocess={() => {}} />);
    expect(screen.getByRole("link", { name: "ledger.xlsx" })).toHaveAttribute("href", `/documents/${d.id}`);
  });

  it("tells the user what to do when there are no documents", () => {
    render(<DocumentTable documents={[]} onReprocess={() => {}} />);
    expect(screen.getByText(/add files above/i)).toBeInTheDocument();
  });
});

describe("StatusBadge", () => {
  it("labels each status in plain words", () => {
    const { rerender } = render(<StatusBadge status="queued" />);
    expect(screen.getByText("Queued")).toBeInTheDocument();
    rerender(<StatusBadge status="failed" />);
    expect(screen.getByText("Failed")).toBeInTheDocument();
    rerender(<StatusBadge status="completed" needsReview={2} />);
    expect(screen.getByText("2 to review")).toBeInTheDocument();
  });
});
