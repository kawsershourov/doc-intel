import { describe, expect, it } from "vitest";

import { parseSheetText } from "../src/lib/sheet";

describe("parseSheetText", () => {
  it("rebuilds the table the backend flattened", () => {
    const text = [
      "Sheet: Ledger",
      "Invoice No | Supplier | Total",
      "Row 1: Invoice No: INV-1; Supplier: Acme; Total: 115.00",
      "Row 2: Invoice No: INV-2; Total: 9.50",
    ].join("\n");
    expect(parseSheetText(text)).toEqual({
      sheet: "Ledger",
      columns: ["Invoice No", "Supplier", "Total"],
      rows: [
        { "Invoice No": "INV-1", Supplier: "Acme", Total: "115.00" },
        { "Invoice No": "INV-2", Total: "9.50" },
      ],
    });
  });

  it("keeps '; ' inside a value when the next part is not a column", () => {
    const text = "Sheet: S\nA | B\nRow 1: A: x; y; B: z";
    expect(parseSheetText(text)?.rows[0]).toEqual({ A: "x; y", B: "z" });
  });

  it("returns null for text that is not a flattened sheet", () => {
    expect(parseSheetText("INVOICE INV-1\nTotal 5.00")).toBeNull();
  });
});
