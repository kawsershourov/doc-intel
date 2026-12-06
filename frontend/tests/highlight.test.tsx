import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { highlight } from "../src/lib/highlight";

describe("highlight", () => {
  it("wraps each query term, case-insensitively", () => {
    const { container } = render(<p>{highlight("Acme Supplies invoice for ACME", "acme invoice")}</p>);
    expect([...container.querySelectorAll("mark")].map((m) => m.textContent)).toEqual(["Acme", "invoice", "ACME"]);
  });

  it("treats regex characters in the query as text", () => {
    const { container } = render(<p>{highlight("total (USD) 5.00", "(usd")}</p>);
    expect(container.querySelector("mark")?.textContent).toBe("(USD");
    expect(container.textContent).toBe("total (USD) 5.00");
  });

  it("returns the text untouched for an empty query", () => {
    const { container } = render(<p>{highlight("abc", "  ")}</p>);
    expect(container.querySelector("mark")).toBeNull();
  });
});
