import assert from "node:assert/strict";
import { chmodSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, describe, it } from "node:test";
import { setTimeout as sleep } from "node:timers/promises";

import { ensureClaudeSession } from "@/lib/acpx";

const IS_WINDOWS = process.platform === "win32";
const SHORT_TIMEOUT_MS = 300;
const SLOW_SECONDS = 30;

let shimDir = "";
let pidFile = "";
let savedPath: string | undefined;

function installShim(body: string): void {
  writeFileSync(join(shimDir, "npx"), `#!/bin/sh\n${body}\n`);
  chmodSync(join(shimDir, "npx"), 0o755);
}

function isAlive(pid: number): boolean {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

async function waitDead(pid: number): Promise<boolean> {
  for (let i = 0; i < 40; i += 1) {
    if (!isAlive(pid)) return true;
    await sleep(50);
  }
  return false;
}

describe("acpx process handling", { skip: IS_WINDOWS }, () => {
  before(() => {
    shimDir = mkdtempSync(join(tmpdir(), "acpx-shim-"));
    pidFile = join(shimDir, "pid");
    savedPath = process.env.PATH;
    process.env.PATH = `${shimDir}:${savedPath ?? ""}`;
  });
  after(() => {
    process.env.PATH = savedPath;
  });

  it("ensureClaudeSession succeeds when acpx exits 0", async () => {
    installShim("exit 0");
    await ensureClaudeSession("/tmp", "desk");
  });

  it("ensureClaudeSession rejects with stderr when acpx fails", async () => {
    installShim("echo boom >&2; exit 3");
    await assert.rejects(ensureClaudeSession("/tmp", "desk"), /boom/);
  });

  it("ensureClaudeSession times out and kills the child", async () => {
    installShim(`echo $$ > ${pidFile}; exec sleep ${SLOW_SECONDS}`);
    await assert.rejects(
      ensureClaudeSession("/tmp", "desk", { timeoutMs: SHORT_TIMEOUT_MS }),
      /timed out/,
    );
    const pid = Number(readFileSync(pidFile, "utf8"));
    assert.equal(await waitDead(pid), true);
  });

  it("ensureClaudeSession kills the child when the signal aborts", async () => {
    installShim(`echo $$ > ${pidFile}; exec sleep ${SLOW_SECONDS}`);
    const controller = new AbortController();
    setTimeout(() => controller.abort(), SHORT_TIMEOUT_MS);
    await assert.rejects(
      ensureClaudeSession("/tmp", "desk", { signal: controller.signal }),
      /aborted/,
    );
    const pid = Number(readFileSync(pidFile, "utf8"));
    assert.equal(await waitDead(pid), true);
  });

  it("ensureClaudeSession does not block the event loop", async () => {
    installShim("sleep 1; exit 0");
    let ticks = 0;
    const timer = setInterval(() => {
      ticks += 1;
    }, 50);
    await ensureClaudeSession("/tmp", "desk");
    clearInterval(timer);
    assert.ok(ticks >= 5, `expected timer ticks during spawn, got ${ticks}`);
  });
});
