import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

const STATIC_DIR = join(process.cwd(), ".next/static");
const FORBIDDEN = ["ACP_WEB_TOKEN", "NEXT_PUBLIC_ACP"];
const secret = process.env.ACP_WEB_TOKEN?.trim();
if (secret) FORBIDDEN.push(secret);

function files(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    return entry.isDirectory() ? files(path) : [path];
  });
}

const hits = files(STATIC_DIR).flatMap((path) => {
  const text = readFileSync(path).toString();
  return FORBIDDEN.filter((needle) => text.includes(needle)).map(
    (needle) =>
      `${path}: ${needle === secret ? "<ACP_WEB_TOKEN value>" : needle}`,
  );
});
if (hits.length > 0) {
  throw new Error(`Secret leaked into the client bundle:\n${hits.join("\n")}`);
}
console.log("Client bundle check: OK");
