import { expect, test } from "@playwright/test";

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

  // An injected inline script without the nonce is blocked by the browser.
  const executed = await page.evaluate(() => {
    const script = document.createElement("script");
    script.textContent = "window.__injected = true";
    document.body.append(script);
    return (window as unknown as { __injected?: boolean }).__injected === true;
  });
  expect(executed).toBe(false);
});
