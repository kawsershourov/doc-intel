import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { doc } from "./fixtures";

const api = vi.hoisted(() => ({
  listDocuments: vi.fn(),
  getMetrics: vi.fn(),
  uploadDocuments: vi.fn(),
  reprocess: vi.fn(),
  reprocessFailed: vi.fn(),
}));
vi.mock("../src/lib/api", async (orig) => ({ ...(await orig<object>()), ...api }));

import { DocumentsConsole } from "../src/components/DocumentsConsole";

const metrics = { documents: { total: 1, by_status: { completed: 1 }, success_rate: 1, failure_rate: 0, pages_processed: 1 },
  invoices: { total: 1, needs_review: 0 }, stage_avg_ms: {} };
const page = (items: ReturnType<typeof doc>[]) => ({ items, total: items.length, page: 1, page_size: 100 });

function renderConsole() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><DocumentsConsole /></QueryClientProvider>);
}

describe("DocumentsConsole", () => {
  beforeEach(() => Object.values(api).forEach((m) => m.mockReset()));

  it("refreshes the queue after an upload so new documents appear", async () => {
    const old = doc({ filename: "old.pdf" });
    const fresh = doc({ filename: "new.pdf", status: "queued", progress: 0, processed_pages: 0 });
    api.listDocuments.mockResolvedValueOnce(page([old])).mockResolvedValue(page([fresh, old]));
    api.getMetrics.mockResolvedValue(metrics);
    api.uploadDocuments.mockResolvedValue({ documents: [fresh], rejected: [] });
    renderConsole();
    await screen.findByRole("link", { name: "old.pdf" });
    fireEvent.change(screen.getByLabelText("Choose files"), { target: { files: [new File(["x"], "new.pdf")] } });
    expect(await screen.findByRole("link", { name: "new.pdf" })).toBeInTheDocument();
    expect(api.listDocuments.mock.calls.length).toBeGreaterThanOrEqual(2);
  });

  it("shows the upload even when the first list request is still in flight", async () => {
    const old = doc({ filename: "old.pdf" });
    const fresh = doc({ filename: "race.pdf", status: "queued", progress: 0, processed_pages: 0 });
    let releaseFirst!: (v: unknown) => void;
    api.listDocuments
      .mockImplementationOnce(() => new Promise((r) => { releaseFirst = r; }))
      .mockResolvedValue(page([fresh, old]));
    api.getMetrics.mockResolvedValue(metrics);
    api.uploadDocuments.mockResolvedValue({ documents: [fresh], rejected: [] });
    renderConsole();
    fireEvent.change(screen.getByLabelText("Choose files"), { target: { files: [new File(["x"], "race.pdf")] } });
    await screen.findByText("1 file queued for processing.");
    releaseFirst(page([old])); // the stale, pre-upload answer arrives last
    expect(await screen.findByRole("link", { name: "race.pdf" })).toBeInTheDocument();
  });

  it("keeps polling while a document is still being processed", async () => {
    const queued = doc({ filename: "slow.pdf", status: "processing", progress: 0.5 });
    api.listDocuments.mockResolvedValueOnce(page([queued])).mockResolvedValue(page([{ ...queued, status: "completed" }]));
    api.getMetrics.mockResolvedValue(metrics);
    renderConsole();
    await waitFor(() => expect(api.listDocuments).toHaveBeenCalledTimes(2), { timeout: 4000 });
    expect(await screen.findByText(/Done|to review/)).toBeInTheDocument();
  });
});
