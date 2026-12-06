import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { InvoiceEditor } from "../src/components/InvoiceEditor";
import { invoice } from "./fixtures";

describe("InvoiceEditor", () => {
  it("shows null field as Not found", () => {
    render(<InvoiceEditor invoice={invoice()} onSave={vi.fn()} />);
    const customer = screen.getByLabelText("Customer");
    expect(customer).toHaveValue("");
    expect(within(customer.closest("div")!.parentElement!).getByText("Not found")).toBeInTheDocument();
  });

  it("submits only changed fields", async () => {
    const onSave = vi.fn();
    render(<InvoiceEditor invoice={invoice()} onSave={onSave} />);
    const total = screen.getByLabelText("Total");
    await userEvent.clear(total);
    await userEvent.type(total, "115.00");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(onSave).toHaveBeenCalledWith({ fields: { total: "115.00" } });
  });

  it("disables Save until something changes", () => {
    render(<InvoiceEditor invoice={invoice()} onSave={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Save changes" })).toBeDisabled();
  });

  it("marks low-confidence fields and exposes the evidence", () => {
    render(<InvoiceEditor invoice={invoice()} onSave={vi.fn()} />);
    const chip = screen.getByText("60%");
    expect(chip).toHaveAttribute("data-tone", "low");
    expect(chip).toHaveAttribute("title", expect.stringContaining("TOTAL 125.00"));
    expect(screen.getByText("95%", { selector: "[data-field=invoice_number]" })).toHaveAttribute("data-tone", "ok");
  });

  it("sends edited line items, and only when they changed", async () => {
    const onSave = vi.fn();
    render(<InvoiceEditor invoice={invoice()} onSave={onSave} />);
    const qty = screen.getAllByLabelText(/quantity, line/i)[0];
    fireEvent.change(qty, { target: { value: "3" } });
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(onSave).toHaveBeenCalledWith({
      line_items: [
        { description: "Paper A4", quantity: "3", unit_price: "25.00", amount: "50.00" },
        { description: "Toner", quantity: "1", unit_price: "50.00", amount: "50.00" },
      ],
    });
  });

  it("approves with any pending edits", async () => {
    const onSave = vi.fn();
    render(<InvoiceEditor invoice={invoice()} onSave={onSave} />);
    await userEvent.type(screen.getByLabelText("Customer"), "Globex");
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(onSave).toHaveBeenCalledWith({ fields: { customer_name: "Globex" }, approve: true });
  });

  it("lists errors before warnings", () => {
    render(<InvoiceEditor invoice={invoice()} onSave={vi.fn()} />);
    const items = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(items[0]).toMatch(/total is 125\.00/);
    expect(items[1]).toMatch(/customer_name was not found/);
  });
});

describe("InvoiceEditor number display", () => {
  it("shows quantities without padded zeros", () => {
    const inv = invoice({ line_items: [{ position: 0, description: "A", quantity: "4.0000", unit_price: "1.50", amount: "6.00" }] });
    render(<InvoiceEditor invoice={inv} onSave={vi.fn()} />);
    expect(screen.getByLabelText("Quantity, line 1")).toHaveValue("4");
    expect(screen.getByRole("button", { name: "Save changes" })).toBeDisabled();
  });
});
