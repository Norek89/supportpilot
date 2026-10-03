import { expect, type APIRequestContext, type Page } from "@playwright/test";

import { linkFromLatestMail } from "./mailpit";

export const PASSWORD = "Ein-sehr-sicheres-Passwort-2026";

// Served by e2e/customer-site.mjs (see playwright.config.ts). Both hosts point to the same
// server but are different origins: only the first one is approved in the widget settings.
export const CUSTOMER_SITE = "http://127.0.0.1:4173";
export const FOREIGN_SITE = "http://localhost:4173";

/** Calls the app API from the signed-in admin page (session cookie + CSRF header). */
export async function adminApi(
  page: Page,
  method: "POST" | "PATCH",
  path: string,
  body: unknown,
): Promise<unknown> {
  const csrf = (await page.context().cookies()).find((c) => c.name.endsWith("sp_csrf"));
  const response = await page.request.fetch(path, {
    method,
    data: body,
    headers: { "X-CSRF-Token": csrf?.value ?? "", Origin: new URL(page.url()).origin },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  return response.json();
}

export async function adminPost(page: Page, path: string, body: unknown): Promise<void> {
  await adminApi(page, "POST", path, body);
}

/** Opens the customer website embedding the widget with the given key. */
export async function openSite(page: Page, site: string, appOrigin: string, key: string) {
  await page.goto(`${site}/?key=${encodeURIComponent(key)}&app=${encodeURIComponent(appOrigin)}`);
}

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
