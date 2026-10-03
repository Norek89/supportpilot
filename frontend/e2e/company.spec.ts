import { readFileSync } from "node:fs";

import { expect, test } from "@playwright/test";

import { PASSWORD, registerAndSignIn } from "./helpers";

test("Unternehmen: Aufbewahrungsfrist, Datenexport und Löschung mit Karenzzeit", async ({
  page,
  request,
}) => {
  const company = `Löschtest ${Date.now()} GmbH`;
  const email = await registerAndSignIn(page, request, { company });
  await page.getByRole("navigation").getByRole("link", { name: "Unternehmen" }).click();
  await expect(page.getByRole("heading", { name: "Unternehmen", exact: true })).toBeVisible();

  // Retention period.
  await page.getByLabel("Löschen nach").selectOption("90");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Die Aufbewahrungsfrist wurde gespeichert.")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Löschen nach")).toHaveValue("90");

  // Data export as a ZIP file.
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export herunterladen" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/^supportpilot-export-.+\.zip$/);
  const zip = readFileSync(await download.path());
  expect(zip.subarray(0, 2).toString()).toBe("PK");

  // Deletion: the button stays disabled until the exact company name is typed.
  await page.getByRole("button", { name: "Löschung beantragen …" }).click();
  const confirm = page.getByRole("button", { name: "Unternehmen endgültig löschen" });
  await page.getByLabel(/Zur Bestätigung den Namen eingeben/).fill("Falscher Name");
  await page.getByLabel("Ihr Passwort").fill(PASSWORD);
  await expect(confirm).toBeDisabled();
  await page.getByLabel(/Zur Bestätigung den Namen eingeben/).fill(company);
  await confirm.click();
  await expect(page.getByRole("heading", { name: "Löschung beantragt" })).toBeVisible();

  // Signed out; signing in again is refused.
  await page.getByRole("link", { name: "Zur Anmeldeseite" }).click();
  await page.getByLabel("E-Mail-Adresse").fill(email);
  await page.getByLabel("Passwort", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page.getByText("Der Zugang Ihres Unternehmens ist derzeit gesperrt.")).toBeVisible();
});
