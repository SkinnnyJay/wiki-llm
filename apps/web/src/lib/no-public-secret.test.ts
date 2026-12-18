import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";

const ROOT = join(import.meta.dirname, "..", "..");
const SKIP = new Set(["node_modules", ".next"]);
const PATTERN = /NEXT_PUBLIC_ACP/;

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    if (SKIP.has(name)) return [];
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return files(path);
    return /\.(ts|tsx|mjs|md|example)$/.test(name) || name === ".env.example"
      ? [path]
      : [];
  });
}

test("no NEXT_PUBLIC_ACP_* variable exists in the web app", () => {
  const self = join(import.meta.dirname, "no-public-secret.test.ts");
  const hits = files(ROOT).filter(
    (f) =>
      f !== self &&
      !f.endsWith("check-client-bundle.mjs") &&
      PATTERN.test(readFileSync(f, "utf8")),
  );
  assert.deepEqual(hits, []);
});
