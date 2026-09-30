import { expect, test, type Page } from "@playwright/test";

import { registerAndSignIn } from "./helpers";

// Served by e2e/customer-site.mjs (see playwright.config.ts). Both hosts point to the same
// server but are different origins: only the first one is approved in the widget settings.
const CUSTOMER_SITE = "http://127.0.0.1:4173";
const FOREIGN_SITE = "http://localhost:4173";

/** Calls the app API from the signed-in admin page (session cookie + CSRF header). */
async function adminPost(page: Page, path: string, body: unknown): Promise<void> {
  const csrf = (await page.context().cookies()).find((c) => c.name.endsWith("sp_csrf"));
  const response = await page.request.post(path, {
    data: body,
    headers: { "X-CSRF-Token": csrf?.value ?? "", Origin: new URL(page.url()).origin },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
}

/** Opens the customer website embedding the widget with the given key. */
async function openSite(page: Page, site: string, appOrigin: string, key: string) {
  await page.goto(`${site}/?key=${encodeURIComponent(key)}&app=${encodeURIComponent(appOrigin)}`);
}

test("Website-Chat: einrichten, auf Kundenwebsite nutzen, Übergabe, Sicherheit", async ({
  page,
  request,
  baseURL,
}) => {
  const appOrigin = new URL(baseURL!).origin;
  await registerAndSignIn(page, request);
  await adminPost(page, "/api/v1/knowledge/faq", {
    question: "Wie lange dauert der Versand?",
    answer: "Der Versand dauert zwei Werktage mit DHL.",
  });

  // Configure the widget in the admin UI.
  await page.getByRole("navigation").getByRole("link", { name: "Website-Chat" }).click();
  await expect(page.getByRole("heading", { name: "Website-Chat" })).toBeVisible();
  await page.getByLabel(/Aktiv/).check();
  await page.getByLabel("Freigegebene Websites").fill(CUSTOMER_SITE);
  await page.getByLabel("Titel").fill("Muster-Shop Hilfe");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Einstellungen gespeichert.")).toBeVisible();
  const snippet = await page.locator("pre code").textContent();
  const key = snippet!.match(/data-key="(wk_[^"]+)"/)![1];

  // A visitor on the customer's website.
  const site = await page.context().newPage();
  let xssFired = false;
  site.on("dialog", async (dialog) => {
    xssFired = true;
    await dialog.dismiss();
  });
  await openSite(site, CUSTOMER_SITE, appOrigin, key);
  await site.getByRole("button", { name: "Chat öffnen" }).click();
  const chat = site.getByRole("dialog", { name: "Muster-Shop Hilfe" });
  await expect(chat).toBeVisible();
  await expect(chat.getByText("Hallo! Wie können wir Ihnen helfen?")).toBeVisible();
  await expect(chat.getByText(/von einer KI/)).toBeVisible(); // AI transparency notice

  // Known question → answer with source.
  await chat.getByLabel("Ihre Nachricht").fill("Wie lange dauert der Versand?");
  await chat.getByRole("button", { name: "Senden" }).click();
  await expect(chat.getByText(/zwei Werktage/).last()).toBeVisible();
  await expect(chat.getByText(/Quellen: FAQ: Wie lange dauert der Versand\?/)).toBeVisible();

  // Markup from the visitor is shown as text, never executed.
  const attack = '<img src=x onerror="alert(1)">';
  await chat.getByLabel("Ihre Nachricht").fill(attack);
  await chat.getByRole("button", { name: "Senden" }).click();
  await expect(chat.getByText(attack)).toBeVisible();

  // Unknown question → honest handover instead of guessing.
  await chat.getByLabel("Ihre Nachricht").fill("Welche Farbe hat Ihr Firmenlogo?");
  await chat.getByRole("button", { name: "Senden" }).click();
  await expect(chat.getByText(/leite Ihre Anfrage an unser Team weiter/)).toBeVisible();

  // Reloading the page keeps the conversation (same browser tab).
  await site.reload();
  await site.getByRole("button", { name: "Chat öffnen" }).click();
  await expect(
    site
      .getByRole("dialog", { name: "Muster-Shop Hilfe" })
      .getByText(/zwei Werktage/)
      .last(),
  ).toBeVisible();
  expect(xssFired).toBe(false);

  // A website that was not approved does not get the chat.
  const foreign = await page.context().newPage();
  const refused = foreign.waitForResponse((r) => r.url().includes("/api/v1/widget/config"));
  await openSite(foreign, FOREIGN_SITE, appOrigin, key);
  expect((await refused).status()).toBe(403);
  await expect(foreign.getByRole("button", { name: "Chat öffnen" })).toHaveCount(0);
});
