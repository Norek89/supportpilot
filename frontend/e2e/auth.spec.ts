import { expect, test } from "@playwright/test";

import { linkFromLatestMail } from "./mailpit";

const PASSWORD = "Ein-sehr-sicheres-Passwort-2026";

function uniqueEmail(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 1e6)}@e2e.example.de`;
}

test("Registrierung → E-Mail-Bestätigung → Anmeldung → Team einladen", async ({
  page,
  request,
}) => {
  const adminEmail = uniqueEmail("admin");

  await page.goto("/register");
  await page.getByLabel("Name des Unternehmens").fill("E2E Testfirma GmbH");
  await page.getByLabel("Ihr Name").fill("Erika Muster");
  await page.getByLabel("Geschäftliche E-Mail-Adresse").fill(adminEmail);
  await page.getByLabel("Passwort", { exact: true }).fill(PASSWORD);
  await page.getByLabel(/Nutzungsbedingungen/).check();
  await page.getByRole("button", { name: "Konto erstellen" }).click();
  await expect(page.getByRole("heading", { name: "Bitte prüfen Sie Ihr Postfach" })).toBeVisible();

  // Login before verification is refused with a helpful message.
  await page.goto("/login");
  await page.getByLabel("E-Mail-Adresse").fill(adminEmail);
  await page.getByLabel("Passwort", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("bestätigen Sie zuerst");

  const verifyPath = await linkFromLatestMail(request, adminEmail, "bestätigen");
  await page.goto(verifyPath);
  await expect(page.getByText("Ihre E-Mail-Adresse ist bestätigt")).toBeVisible();
  // The one-time token is removed from the address bar.
  expect(page.url()).not.toContain("token=");

  await page.goto("/login");
  await page.getByLabel("E-Mail-Adresse").fill(adminEmail);
  await page.getByLabel("Passwort", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByRole("heading", { name: "Willkommen, Erika Muster!" })).toBeVisible();

  // Invite an operator.
  const operatorEmail = uniqueEmail("operator");
  await page.getByRole("navigation").getByRole("link", { name: "Team" }).click();
  await page.getByRole("button", { name: "Person einladen" }).click();
  await page.getByLabel("E-Mail-Adresse").fill(operatorEmail);
  await page.getByRole("button", { name: "Einladung senden" }).click();
  await expect(page.getByRole("main").getByRole("status")).toContainText(operatorEmail);
  await expect(page.getByRole("cell", { name: operatorEmail })).toBeVisible();
  await expect(page.getByText("Eingeladen")).toBeVisible();

  // Sign out; protected pages send the user back to the login page.
  await page.getByRole("button", { name: "Abmelden" }).first().click();
  await expect(page).toHaveURL(/\/login/);
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login\?next=%2Fdashboard/);
});

test("Falsche Zugangsdaten zeigen eine neutrale Fehlermeldung", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("E-Mail-Adresse").fill(uniqueEmail("unknown"));
  await page.getByLabel("Passwort", { exact: true }).fill("falsches-passwort-123");
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toHaveText(
    "E-Mail-Adresse oder Passwort ist falsch.",
  );
});

test("Englische Oberfläche ist unter /en erreichbar", async ({ page }) => {
  await page.goto("/en/login");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
});
