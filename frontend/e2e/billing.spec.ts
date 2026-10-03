import { createHmac } from "node:crypto";

import { expect, test } from "@playwright/test";

import { registerAndSignIn } from "./helpers";

// Same secret as STRIPE_WEBHOOK_SECRET of the stack (CI uses the fake billing provider).
const WEBHOOK_SECRET = process.env.E2E_STRIPE_WEBHOOK_SECRET;

function signedWebhook(event: object): { data: string; headers: Record<string, string> } {
  const data = JSON.stringify(event);
  const timestamp = Math.floor(Date.now() / 1000);
  const signature = createHmac("sha256", WEBHOOK_SECRET!)
    .update(`${timestamp}.${data}`)
    .digest("hex");
  return {
    data,
    headers: {
      "Content-Type": "application/json",
      "Stripe-Signature": `t=${timestamp},v1=${signature}`,
    },
  };
}

test("Abrechnung: Testphase, Tarif wählen, Zahlung per Webhook bestätigt", async ({
  page,
  request,
}) => {
  test.skip(!WEBHOOK_SECRET, "keine Test-Abrechnung konfiguriert");
  await registerAndSignIn(page, request);
  const me = (await (await page.request.get("/api/v1/auth/me")).json()) as {
    company: { id: string };
  };

  await page.getByRole("navigation").getByRole("link", { name: "Abrechnung" }).click();
  await expect(page.getByRole("heading", { name: "Abrechnung", exact: true })).toBeVisible();
  await expect(page.getByText(/Kostenlos testen bis/)).toBeVisible();
  await expect(page.getByText("Testphase").first()).toBeVisible();

  // Choosing a plan leads to the (fake) Stripe checkout.
  const business = page.locator("div", { has: page.getByRole("heading", { name: "Business" }) });
  await business.getByRole("button", { name: "Tarif wählen" }).last().click();
  await expect(page).toHaveURL(/checkout=fake/);

  // Stripe confirms the subscription.
  const webhook = signedWebhook({
    id: `evt_${Date.now()}`,
    object: "event",
    type: "customer.subscription.updated",
    created: Math.floor(Date.now() / 1000),
    data: {
      object: {
        id: "sub_e2e",
        object: "subscription",
        customer: "cus_e2e",
        status: "active",
        cancel_at_period_end: false,
        metadata: { company_id: me.company.id },
        items: {
          data: [
            {
              price: { id: "price_fake_business" },
              current_period_end: Math.floor(Date.now() / 1000) + 30 * 86400,
            },
          ],
        },
      },
    },
  });
  const response = await request.post("/api/v1/billing/webhook", webhook);
  expect(response.ok(), await response.text()).toBeTruthy();

  await page.goto("/billing");
  await expect(page.getByText("Aktiv", { exact: true })).toBeVisible();
  await expect(page.getByText("Ihr aktueller Tarif")).toBeVisible();
  await expect(page.getByText(/Verlängert sich automatisch am/)).toBeVisible();

  // A forged webhook is rejected.
  const forged = await request.post("/api/v1/billing/webhook", {
    data: webhook.data,
    headers: { "Content-Type": "application/json", "Stripe-Signature": "t=1,v1=deadbeef" },
  });
  expect(forged.status()).toBe(400);
});
