import { expect, test, type Page } from "@playwright/test";

test("Strenge Content Security Policy mit Nonce, ohne Verstöße", async ({ page }) => {
  const violations: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error" && /Content Security Policy/i.test(message.text())) {
      violations.push(message.text());
    }
  });

  const response = await page.goto("/login");
  const csp = response?.headers()["content-security-policy"] ?? "";
  expect(csp).toContain("'strict-dynamic'");
  expect(csp).toMatch(/'nonce-[A-Za-z0-9+/=]+'/);
  expect(csp).not.toMatch(/script-src[^;]*'unsafe-inline'/);
  expect(csp).toContain("frame-ancestors 'none'");

  // The page works (hydrated) under this policy.
  await page.getByLabel("E-Mail-Adresse").fill("niemand@e2e.example.de");
  await expect(page.getByRole("button", { name: "Anmelden" })).toBeEnabled();
  expect(violations).toEqual([]);

  // A fresh nonce per request.
  const second = await page.request.get("/login");
  expect(second.headers()["content-security-policy"]).not.toBe(csp);

  // Typical XSS payload (injected markup with an inline event handler) is blocked ...
  expect(await injectMarkup(page)).toBe(false);
});

test("Gegenprobe: ohne CSP würde dieselbe Einschleusung ausgeführt", async ({ browser }) => {
  // Proves that the test above is meaningful: with the policy bypassed the payload runs.
  const context = await browser.newContext({ bypassCSP: true });
  const page = await context.newPage();
  await page.goto("/login");
  expect(await injectMarkup(page)).toBe(true);
  await context.close();
});

async function injectMarkup(page: Page): Promise<boolean> {
  await page.evaluate(() => {
    const container = document.createElement("div");
    container.innerHTML = '<img src="/xss-test-missing.png" onerror="window.__injected = true">';
    document.body.append(container);
  });
  await page.waitForTimeout(1000);
  return page.evaluate(() => (window as unknown as { __injected?: boolean }).__injected === true);
}
