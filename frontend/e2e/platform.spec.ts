import { expect, test } from "@playwright/test";

import { registerAndSignIn } from "./helpers";

// The superadmin is created by the CI workflow (python -m app.cli create-superadmin).
const SUPERADMIN_EMAIL = process.env.E2E_SUPERADMIN_EMAIL;
const SUPERADMIN_PASSWORD = process.env.E2E_SUPERADMIN_PASSWORD;

test("Superadmin sperrt ein Unternehmen und hebt die Sperre wieder auf", async ({
  page,
  request,
  browser,
}) => {
  test.skip(!SUPERADMIN_EMAIL || !SUPERADMIN_PASSWORD, "kein Superadmin konfiguriert");
  const company = `Sperrtest ${Date.now()} GmbH`;
  await registerAndSignIn(page, request, { company });

  const platformContext = await browser.newContext();
  const platform = await platformContext.newPage();
  await platform.goto("/platform/login");
  await platform.getByLabel("E-Mail-Adresse").fill(SUPERADMIN_EMAIL!);
  await platform.getByLabel("Passwort", { exact: true }).fill(SUPERADMIN_PASSWORD!);
  await platform.getByRole("button", { name: "Anmelden" }).click();
  await expect(platform.getByRole("heading", { name: "Plattform-Übersicht" })).toBeVisible();
  await expect(platform.getByText(/nur Nutzungszahlen/)).toBeVisible();

  await platform.getByLabel("Unternehmen suchen").fill(company);
  await platform.getByRole("button", { name: company }).click();
  await platform.getByRole("button", { name: "Unternehmen sperren" }).click();
  await platform.getByRole("button", { name: "Ja, sperren" }).click();
  await expect(platform.getByRole("button", { name: "Sperre aufheben" })).toBeVisible();
  await expect(platform.getByRole("cell", { name: "Gesperrt" })).toBeVisible();

  // The company's admin loses access immediately.
  await page.reload();
  await expect(page).toHaveURL(/\/login/);

  await platform.getByRole("button", { name: "Sperre aufheben" }).click();
  await expect(platform.getByRole("cell", { name: "Aktiv" })).toBeVisible();
  await expect(platform.getByText("Wieder freigeschaltet")).toBeVisible();

  await platformContext.close();
});
