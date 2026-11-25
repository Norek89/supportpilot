import { expect, test } from "@playwright/test";

import { adminApi, adminPost, CUSTOMER_SITE, openSite, registerAndSignIn } from "./helpers";

test("Benachrichtigung bei neuer Anfrage und Suche mit Strg+K", async ({
  page,
  request,
  baseURL,
  browser,
}) => {
  const appOrigin = new URL(baseURL!).origin;
  await registerAndSignIn(page, request);
  await adminPost(page, "/api/v1/knowledge/faq", {
    question: "Wie lange dauert der Versand?",
    answer: "Der Versand dauert zwei Werktage mit DHL.",
  });
  const channel = (await adminApi(page, "PATCH", "/api/v1/channels/widget", {
    is_enabled: true,
    allowed_origins: [CUSTOMER_SITE],
  })) as { public_key: string };

  // A customer asks something the knowledge base does not cover.
  const visitorContext = await browser.newContext();
  const site = await visitorContext.newPage();
  await openSite(site, CUSTOMER_SITE, appOrigin, channel.public_key);
  await site.getByRole("button", { name: "Chat öffnen" }).click();
  const chat = site.getByRole("dialog");
  await chat.getByLabel("Ihre Nachricht").fill("Kann ich mit Bitcoin bezahlen?");
  await chat.getByRole("button", { name: "Senden" }).click();
  await expect(chat.getByText(/leite Ihre Anfrage an unser Team weiter/)).toBeVisible();
  await visitorContext.close();

  // The bell shows it as unread; clicking opens the conversation.
  await page.reload();
  const bell = page.getByRole("button", { name: /Benachrichtigungen \(1 ungelesen\)/ });
  await expect(bell).toBeVisible();
  await bell.click();
  const panel = page.getByRole("dialog", { name: "Benachrichtigungen" });
  await panel.getByRole("button", { name: "Alle als gelesen markieren" }).click();
  await expect(page.getByRole("button", { name: "Benachrichtigungen", exact: true })).toBeVisible();
  await panel
    .getByRole("button", { name: /Neue Anfrage wartet: #1 Kann ich mit Bitcoin bezahlen\?/ })
    .click();
  await expect(page).toHaveURL(/\/inbox\?c=/);
  await expect(
    page.getByRole("heading", { name: /#1 · Kann ich mit Bitcoin bezahlen\?/ }),
  ).toBeVisible();

  // Ctrl+K search: FAQ and ticket are found; Enter opens the first hit.
  await page.goto("/dashboard");
  // The shortcut works once the app has loaded (the search field in the top bar is visible).
  await expect(
    page.getByRole("button", { name: /Gespräche, Tickets, Wissen suchen/ }),
  ).toBeVisible();
  const search = page.getByRole("combobox", { name: "Suche" });
  await expect(async () => {
    await page.keyboard.press("Control+k");
    await expect(search).toBeVisible({ timeout: 1_000 });
  }).toPass();
  await search.fill("Versand");
  await expect(page.getByRole("option", { name: /Wie lange dauert der Versand\?/ })).toBeVisible();
  await search.fill("Bitcoin");
  const ticket = page.getByRole("option", { name: /#1 Kann ich mit Bitcoin bezahlen\?/ }).first();
  await expect(ticket).toBeVisible();
  await search.press("Enter");
  await expect(page).toHaveURL(/\/inbox\?c=/);
});
