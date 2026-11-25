// Fails if a translation is not valid ICU syntax or the locales have different keys.
// Typical mistake: a literal "<tag>" in a text (must be escaped as '<tag>').
import { readFileSync } from "node:fs";

import { IntlMessageFormat } from "intl-messageformat";

const LOCALES = ["de", "en"];
const errors = [];

function walk(node, path, out) {
  for (const [key, value] of Object.entries(node)) {
    const id = path ? `${path}.${key}` : key;
    if (typeof value === "string") out.set(id, value);
    else walk(value, id, out);
  }
  return out;
}

const messages = Object.fromEntries(
  LOCALES.map((locale) => [
    locale,
    walk(
      JSON.parse(readFileSync(new URL(`../messages/${locale}.json`, import.meta.url))),
      "",
      new Map(),
    ),
  ]),
);

for (const locale of LOCALES) {
  for (const [id, text] of messages[locale]) {
    try {
      new IntlMessageFormat(text, locale);
    } catch (error) {
      errors.push(`${locale}: ${id}: ${error.message}`);
    }
  }
}

const [first, ...others] = LOCALES;
for (const locale of others) {
  for (const id of messages[first].keys()) {
    if (!messages[locale].has(id)) errors.push(`${locale}: missing key ${id}`);
  }
  for (const id of messages[locale].keys()) {
    if (!messages[first].has(id)) errors.push(`${first}: missing key ${id}`);
  }
}

if (errors.length > 0) {
  console.error(errors.join("\n"));
  process.exit(1);
}
console.log(`Translations OK (${messages[first].size} keys, ${LOCALES.join(", ")})`);
