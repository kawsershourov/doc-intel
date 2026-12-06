import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

const run = JSON.parse(readFileSync(path.join(__dirname, ".fixtures", "run.json"), "utf8")) as {
  pdf: string; xlsx: string; pdf_name: string; xlsx_name: string;
  first: string; second: string; correct_total: string; wrong_total: string;
};

test("upload, correct, search and reconcile", async ({ page }) => {
  // 1. Upload a PDF and a spreadsheet; both go through the worker.
  await page.goto("/");
  await page.getByLabel("Choose files").setInputFiles([run.pdf, run.xlsx]);
  await expect(page.getByText("2 files queued for processing.")).toBeVisible();
  const pdfRow = page.getByRole("row", { name: new RegExp(run.pdf_name) });
  const xlsxRow = page.getByRole("row", { name: new RegExp(run.xlsx_name) });
  await expect(pdfRow.getByText(/to review|Done/)).toBeVisible({ timeout: 90_000 });
  await expect(xlsxRow.getByText(/to review|Done/)).toBeVisible({ timeout: 90_000 });

  // 2. Open the PDF; the second invoice carries the seeded arithmetic error.
  await pdfRow.getByRole("link", { name: run.pdf_name }).click();
  const card = page.locator("article").filter({ has: page.getByRole("heading", { name: run.second }) });
  await expect(card.getByText(/TOTAL_MISMATCH/)).toBeVisible();
  const before = await card.getByRole("listitem").count();

  // 3. Correct the total and save; validation re-runs and the mismatch disappears.
  await card.getByLabel("Total", { exact: true }).fill(run.correct_total);
  await card.getByRole("button", { name: "Save changes" }).click();
  await expect(card.getByText(/TOTAL_MISMATCH/)).toHaveCount(0);
  // the mismatch goes, and so does any low-confidence warning on the corrected total
  expect(await card.getByRole("listitem").count()).toBeLessThan(before);
  await card.getByText("Correction history").click();
  await expect(card.getByRole("cell", { name: "total" })).toBeVisible();

  // 4. Search finds the invoice by number in every mode.
  await page.getByRole("link", { name: "Search" }).click();
  for (const mode of ["Keyword", "Semantic", "Hybrid"]) {
    await page.getByRole("radio", { name: mode }).check();
    await page.getByRole("searchbox").fill(run.first);
    await page.getByRole("button", { name: "Search" }).click();
    await expect(page.getByRole("link", { name: run.first }).first()).toBeVisible();
  }

  // 5. Reconcile the PDF against the ledger: after the correction both invoices agree.
  await page.getByRole("link", { name: "Reconcile" }).click();
  await page.getByRole("group", { name: "Left side" }).getByLabel(new RegExp(run.pdf_name)).check();
  await page.getByRole("group", { name: "Right side" }).getByLabel(new RegExp(run.xlsx_name)).check();
  await page.getByRole("button", { name: "Run reconciliation" }).click();
  await expect(page.getByTestId("summary-matched")).toHaveText(/2/);
  await expect(page.getByTestId("summary-field_mismatch")).toHaveText(/0/);
});
