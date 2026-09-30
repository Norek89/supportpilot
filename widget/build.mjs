// Builds the single-file widget bundle. Output directory can be overridden with WIDGET_OUT_DIR
// (the frontend serves it from /widget/v1.js).
import { build } from "esbuild";
import { statSync } from "node:fs";
import { join } from "node:path";

const outDir = process.env.WIDGET_OUT_DIR ?? "dist";
const outfile = join(outDir, "v1.js");
const MAX_BYTES = 25 * 1024; // keep the customer's page fast

await build({
  entryPoints: ["src/index.ts"],
  bundle: true,
  minify: true,
  format: "iife",
  target: ["es2019"],
  legalComments: "none",
  outfile,
});

const size = statSync(outfile).size;
console.log(`widget: ${outfile} (${(size / 1024).toFixed(1)} KB)`);
if (size > MAX_BYTES) {
  console.error(`widget bundle exceeds ${MAX_BYTES / 1024} KB`);
  process.exit(1);
}
