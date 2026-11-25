import { expect, test } from "@playwright/test";

import { adminApi, adminPost, CUSTOMER_SITE, openSite, registerAndSignIn } from "./helpers";

test("Übergabe: Kunde fragt, Team übernimmt live, antwortet, beendet – Ticket gelöst", async ({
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

  // The operator keeps the inbox open (live updates).
  await page.getByRole("navigation").getByRole("link", { name: "Posteingang" }).click();
  await expect(page.getByRole("heading", { name: "Posteingang" })).toBeVisible();
  await expect(page.getByText("Live", { exact: true })).toBeVisible();

  // A customer asks something the knowledge base does not cover (separate browser profile).
  const visitorContext = await browser.newContext();
  const site = await visitorContext.newPage();
  await openSite(site, CUSTOMER_SITE, appOrigin, channel.public_key);
  await site.getByRole("button", { name: "Chat öffnen" }).click();
  const chat = site.getByRole("dialog");
  await chat.getByLabel("Ihre Nachricht").fill("Kann ich mit Bitcoin bezahlen?");
  await chat.getByRole("button", { name: "Senden" }).click();
  await expect(chat.getByText(/leite Ihre Anfrage an unser Team weiter/)).toBeVisible();

  // It appears in the operator's inbox without reloading.
  const entry = page.getByRole("button", { name: /#1 Kann ich mit Bitcoin bezahlen\?/ });
  await expect(entry).toBeVisible({ timeout: 15_000 });
  await entry.click();
  await page.getByRole("button", { name: "Übernehmen" }).click();

  // The visitor is told live that a human is there.
  await expect(
    chat.getByText("Eine Mitarbeiterin oder ein Mitarbeiter ist jetzt für Sie da."),
  ).toBeVisible();

  // Operator → visitor (live).
  await page.getByLabel("Antwort an den Kunden").fill("Leider nein – aber per PayPal.");
  await page.getByRole("button", { name: "Senden" }).click();
  await expect(chat.getByText("Leider nein – aber per PayPal.")).toBeVisible();

  // Visitor → operator (live).
  await chat.getByLabel("Ihre Nachricht").fill("Alles klar, danke!");
  await chat.getByRole("button", { name: "Senden" }).click();
  await expect(page.getByText("Alles klar, danke!")).toBeVisible();

  // Internal note stays internal.
  await page.getByLabel("Notiz hinzufügen").fill("FAQ zu Kryptowährungen ergänzen");
  await page.getByRole("button", { name: "Notiz hinzufügen" }).click();
  await expect(page.getByText("FAQ zu Kryptowährungen ergänzen")).toBeVisible();
  await expect(chat.getByText("FAQ zu Kryptowährungen")).toHaveCount(0);

  // Close the conversation.
  await page.getByRole("button", { name: "Gespräch beenden" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Bestätigen" }).click();
  await expect(chat.getByText(/Das Gespräch wurde beendet/)).toBeVisible();

  // The visitor can simply keep writing: a new conversation starts, the assistant answers.
  await chat.getByLabel("Ihre Nachricht").fill("Wie lange dauert der Versand?");
  await chat.getByRole("button", { name: "Senden" }).click();
  await expect(chat.getByText(/zwei Werktage/).last()).toBeVisible();

  // The ticket is resolved.
  await page.getByRole("navigation").getByRole("link", { name: "Tickets" }).click();
  await page.getByRole("tab", { name: "Gelöst" }).click();
  await expect(page.getByRole("cell", { name: "Kann ich mit Bitcoin bezahlen?" })).toBeVisible();

  await visitorContext.close();
});
