import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end run against the real stack: Postgres + Redis must be running (`make db`).
 * Playwright starts the API, the worker (heuristic extraction, no API key needed) and the web app.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  globalSetup: "./e2e/global-setup.ts",
  use: { baseURL: "http://localhost:3000", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    { command: "./e2e/start-backend.sh", url: "http://localhost:8000/api/health", reuseExistingServer: true, timeout: 120_000 },
    { command: "npm run dev", url: "http://localhost:3000", reuseExistingServer: true, timeout: 120_000 },
  ],
});
