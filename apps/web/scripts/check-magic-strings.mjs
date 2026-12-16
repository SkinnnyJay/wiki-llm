import { readdirSync, readFileSync } from "node:fs";
import { extname, join, relative, resolve } from "node:path";
import ts from "typescript";

const MIN_LENGTH = 4;
const MIN_OCCURRENCES = 3;
const EXTENSIONS = new Set([".ts", ".tsx", ".js", ".jsx", ".mjs"]);
const TEST_FILE = /\.test\.[a-z]+$/;
const REPO_ROOT = resolve(import.meta.dirname, "../../..");
const PACKAGES = [
  ["apps/web/src", "apps/web/scripts"],
  ["templates/site"],
  ["templates/graph-bundle"],
];

function sourceFiles(directory) {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) {
      return sourceFiles(path);
    }
    const isSource =
      EXTENSIONS.has(extname(entry.name)) && !TEST_FILE.test(entry.name);
    return isSource ? [path] : [];
  });
}

function isModuleSpecifier(node) {
  const { parent } = node;
  if (ts.isImportDeclaration(parent) || ts.isExportDeclaration(parent)) {
    return parent.moduleSpecifier === node;
  }
  return (
    ts.isCallExpression(parent) &&
    parent.expression.kind === ts.SyntaxKind.ImportKeyword
  );
}

function isExempt(node) {
  const { parent } = node;
  return (
    isModuleSpecifier(node) ||
    ts.isLiteralTypeNode(parent) ||
    ts.isExpressionStatement(parent) ||
    parent.name === node
  );
}

function collect(path, occurrences) {
  const source = ts.createSourceFile(
    path,
    readFileSync(path, "utf8"),
    ts.ScriptTarget.Latest,
    true,
  );
  const visit = (node) => {
    if (
      ts.isStringLiteralLike(node) &&
      node.text.trim().length >= MIN_LENGTH &&
      !isExempt(node)
    ) {
      const { line } = source.getLineAndCharacterOfPosition(node.getStart());
      const places = occurrences.get(node.text) ?? [];
      places.push(`${relative(REPO_ROOT, path)}:${line + 1}`);
      occurrences.set(node.text, places);
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
}

let violations = 0;
for (const roots of PACKAGES) {
  const occurrences = new Map();
  for (const root of roots) {
    for (const path of sourceFiles(join(REPO_ROOT, root))) {
      collect(path, occurrences);
    }
  }
  for (const [text, places] of occurrences) {
    if (places.length >= MIN_OCCURRENCES) {
      violations += 1;
      console.error(`${JSON.stringify(text)} x${places.length}`);
      console.error(`  ${places.join("\n  ")}`);
    }
  }
}

if (violations > 0) {
  console.error(`${violations} repeated string literal(s); name them.`);
  process.exitCode = 1;
}
