import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { doc } from "./fixtures";

const api = vi.hoisted(() => ({ getDocument: vi.fn(), getResults: vi.fn(), reprocess: vi.fn() }));
vi.mock("../src/lib/api", async (orig) => ({ ...(await orig<object>()), ...api }));
vi.mock("next/navigation", () => ({ useParams: () => ({ id: "doc-1" }) }));

import { ApiError } from "../src/lib/api";
import { DocumentInspector } from "../src/components/DocumentInspector";

describe("DocumentInspector", () => {
  it("says why a reprocess was refused instead of doing nothing", async () => {
    api.getDocument.mockResolvedValue({ ...doc({ id: "doc-1", status: "failed", error_code: "OCR_FAILED",
      error_message: "OCR crashed." }), events: [] });
    api.reprocess.mockRejectedValue(new ApiError(409, "Document is being processed right now."));
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><DocumentInspector /></QueryClientProvider>);
    fireEvent.click(await screen.findByRole("button", { name: "Reprocess" }));
    expect(await screen.findByText(/Reprocess was refused: Document is being processed right now\./)).toBeInTheDocument();
  });
});
