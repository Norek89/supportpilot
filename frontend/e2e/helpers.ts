import { expect, type APIRequestContext, type Page } from "@playwright/test";

import { linkFromLatestMail } from "./mailpit";

export const PASSWORD = "Ein-sehr-sicheres-Passwort-2026";

export function uniqueEmail(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 1e6)}@e2e.example.de`;
}

/** Registers a company, confirms the e-mail via Mailpit and signs in. */
export async function registerAndSignIn(
  page: Page,
  request: APIRequestContext,
  { company = "E2E Testfirma GmbH", name = "Erika Muster" } = {},
): Promise<string> {
  const email = uniqueEmail("admin");
  await page.goto("/register");
  await page.getByLabel("Name des Unternehmens").fill(company);
  await page.getByLabel("Ihr Name").fill(name);
  await page.getByLabel("Geschäftliche E-Mail-Adresse").fill(email);
  await page.getByLabel("Passwort", { exact: true }).fill(PASSWORD);
  await page.getByLabel(/Nutzungsbedingungen/).check();
  await page.getByRole("button", { name: "Konto erstellen" }).click();
  await expect(page.getByRole("heading", { name: "Bitte prüfen Sie Ihr Postfach" })).toBeVisible();

  await page.goto(await linkFromLatestMail(request, email, "bestätigen"));
  await expect(page.getByText("Ihre E-Mail-Adresse ist bestätigt")).toBeVisible();

  await page.goto("/login");
  await page.getByLabel("E-Mail-Adresse").fill(email);
  await page.getByLabel("Passwort", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  return email;
}
