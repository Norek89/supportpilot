import { expect, test } from "@playwright/test";

import { registerAndSignIn } from "./helpers";

const SHIPPING = [
  "Versand und Lieferung",
  "",
  "Wir versenden alle Bestellungen innerhalb von zwei Werktagen mit DHL.",
  "Der Versand innerhalb Deutschlands ist ab 50 Euro Bestellwert kostenlos.",
].join("\n");

test("Wissensdatenbank: Dokument hochladen, FAQ anlegen, Antwort testen", async ({
  page,
  request,
}) => {
  await registerAndSignIn(page, request);
  await page.getByRole("navigation").getByRole("link", { name: "Wissensdatenbank" }).click();
  await expect(page.getByRole("heading", { name: "Wissensdatenbank" })).toBeVisible();

  // Upload a text document; it is processed in the background until "Bereit".
  await page.getByLabel("Datei auswählen").setInputFiles({
    name: "versandbedingungen.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(SHIPPING, "utf-8"),
  });
  await page.getByLabel("Titel").fill("Versandbedingungen");
  await page.getByRole("button", { name: "Datei hochladen" }).click();
  const row = page.getByRole("row", { name: /Versandbedingungen/ });
  await expect(row).toBeVisible();
  await expect(row.getByText("Bereit")).toBeVisible({ timeout: 30_000 });

  // A rejected upload shows a clear message (executables are refused by content).
  await page.getByLabel("Datei auswählen").setInputFiles({
    name: "rechnung.txt",
    mimeType: "text/plain",
    buffer: Buffer.from([0x4d, 0x5a, 0x90, 0x00, 0x03, 0x00, 0x00, 0x00]),
  });
  await page.getByRole("button", { name: "Datei hochladen" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText(
    "Dieser Dateityp wird nicht unterstützt",
  );

  // FAQ
  await page.getByRole("tab", { name: "Häufige Fragen" }).click();
  await page.getByRole("button", { name: "Frage hinzufügen" }).click();
  await page.getByLabel("Frage", { exact: true }).fill("Welche Zahlungsarten bieten Sie an?");
  await page
    .getByLabel("Antwort", { exact: true })
    .fill("Sie können per Rechnung, PayPal oder Kreditkarte bezahlen.");
  await page.getByRole("button", { name: "Speichern" }).click();
  await expect(page.getByText("Welche Zahlungsarten bieten Sie an?")).toBeVisible();
  await expect(page.getByText("Bereit")).toBeVisible({ timeout: 30_000 });

  // Test answers: known question → answer with source; unknown → handover, no guessing.
  await page.getByRole("tab", { name: "Antwort testen" }).click();
  await page.getByLabel("Kundenfrage").fill("Welche Zahlungsarten gibt es?");
  await page.getByRole("button", { name: "Antwort testen" }).click();
  await expect(page.getByRole("heading", { name: "Antwort des Assistenten" })).toBeVisible();
  await expect(page.getByText("PayPal").first()).toBeVisible();
  await expect(page.getByText("Verwendete Quellen")).toBeVisible();

  await page.getByLabel("Kundenfrage").fill("Welche Farbe hat das Logo der Kaffeemaschine?");
  await page.getByRole("button", { name: "Antwort testen" }).click();
  await expect(page.getByRole("heading", { name: "Übergabe an einen Menschen" })).toBeVisible();
});
