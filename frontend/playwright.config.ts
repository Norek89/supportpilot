import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests against a running stack (docker compose or local dev servers).
 *   E2E_BASE_URL  – web app, default http://localhost:8080 (Caddy in docker compose)
 *   MAILPIT_URL   – Mailpit API for reading e-mails, default http://localhost:8025
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  // JUnit + HTML are always written so every run (passed and failed) can be published.
  reporter: [
    [process.env.CI ? "github" : "list"],
    ["html", { open: "never" }],
    ["junit", { outputFile: "reports/e2e-junit.xml" }],
  ],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:8080",
    locale: "de-DE",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  // A fake customer website on another origin that embeds the chat widget.
  webServer: {
    command: "node e2e/customer-site.mjs",
    url: "http://127.0.0.1:4173/?key=wk_healthcheck&app=http://localhost",
    reuseExistingServer: !process.env.CI,
    timeout: 20_000,
  },
});
