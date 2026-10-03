import { expect, test } from "@playwright/test";

import { adminApi, adminPost, CUSTOMER_SITE, openSite, registerAndSignIn } from "./helpers";

test("Dashboard: Kennzahlen, Wissenslücke als FAQ beantworten – der Assistent kann es danach", async ({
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

  // Fresh company: no figures yet, the setup steps are shown.
  await expect(page.getByRole("heading", { name: "Die nächsten Schritte" })).toBeVisible();

  // A customer asks something the knowledge base does not cover.
  const visitorContext = await browser.newContext();
  const site = await visitorContext.newPage();
  await openSite(site, CUSTOMER_SITE, appOrigin, channel.public_key);
  await site.getByRole("button", { name: "Chat öffnen" }).click();
  const chat = site.getByRole("dialog");
  await chat.getByLabel("Ihre Nachricht").fill("Kann ich mit Bitcoin bezahlen?");
  await chat.getByRole("button", { name: "Senden" }).click();
  await expect(chat.getByText(/leite Ihre Anfrage an unser Team weiter/)).toBeVisible();

  // The overview shows the conversation, the handover and the knowledge gap.
  await page.reload();
  const tile = (label: string) => page.getByText(label, { exact: true }).first().locator("..");
  await expect(tile("Gespräche")).toContainText("1");
  await expect(tile("An das Team übergeben")).toContainText("1");
  await expect(tile("Automatisch gelöst")).toContainText(/0\s%/);
  await expect(page.getByText("Keine passende Antwort gefunden").first()).toBeVisible();

  // The daily values are also available as a table (accessibility).
  await page.getByRole("button", { name: "Als Tabelle anzeigen" }).click();
  await expect(page.getByRole("columnheader", { name: "Übergeben" })).toBeVisible();
  await page.getByRole("button", { name: "Als Diagramm anzeigen" }).click();

  // Close the gap with an FAQ entry.
  const gaps = page.locator("section, div").filter({
    has: page.getByRole("heading", { name: /Wissenslücken/ }),
  });
  await expect(gaps.getByText("Kann ich mit Bitcoin bezahlen?")).toBeVisible();
  await page.getByRole("button", { name: "Als FAQ beantworten" }).click();
  await page
    .getByLabel("Antwort", { exact: true })
    .fill("Ja, Bitcoin akzeptieren wir über unseren Zahlungsdienstleister.");
  await page.getByRole("button", { name: "FAQ speichern" }).click();
  await expect(page.getByText("Die FAQ wurde angelegt")).toBeVisible();
  await expect(page.getByText("Keine offenen Wissenslücken. Sehr gut!")).toBeVisible();

  // Once indexed, the assistant answers the same question itself (new conversation).
  await expect
    .poll(
      async () => {
        const faq = (await (await page.request.get("/api/v1/knowledge/faq")).json()) as {
          items: { status: string }[];
        };
        return faq.items.every((i) => i.status === "ready");
      },
      { timeout: 30_000 },
    )
    .toBe(true);
  const nextContext = await browser.newContext();
  const nextSite = await nextContext.newPage();
  await openSite(nextSite, CUSTOMER_SITE, appOrigin, channel.public_key);
  await nextSite.getByRole("button", { name: "Chat öffnen" }).click();
  const nextChat = nextSite.getByRole("dialog");
  await nextChat.getByLabel("Ihre Nachricht").fill("Kann ich mit Bitcoin bezahlen?");
  await nextChat.getByRole("button", { name: "Senden" }).click();
  await expect(nextChat.getByText(/Zahlungsdienstleister/)).toBeVisible();

  await visitorContext.close();
  await nextContext.close();
});
