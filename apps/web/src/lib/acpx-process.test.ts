import assert from "node:assert/strict";
import {
  chmodSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, describe, it } from "node:test";
import { setTimeout as sleep } from "node:timers/promises";

import { ensureClaudeSession, streamAcpxClaudePrompt } from "@/lib/acpx";

const IS_WINDOWS = process.platform === "win32";
const SHORT_TIMEOUT_MS = 300;
const SLOW_SECONDS = 30;
const MAX_ABORT_MS = 5000;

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

  it("removes the prompt dir and kills acpx when the stream is abandoned", async () => {
    const scratch = mkdtempSync(join(tmpdir(), "acpx-tmp-"));
    const savedTmp = process.env.TMPDIR;
    process.env.TMPDIR = scratch;
    try {
      installShim(
        `echo $$ > ${pidFile}; echo '{"type":"text","text":"hi"}'; exec sleep ${SLOW_SECONDS}`,
      );
      const stream = streamAcpxClaudePrompt({
        workspace: "/tmp",
        sessionName: "desk",
        prompt: "hello",
        systemPrompt: "sys",
      });
      const first = await stream.next();
      assert.equal(first.value, "hi");
      assert.ok(readdirSync(scratch).some((n) => n.startsWith("acpx-prompt-")));
      await stream.return(undefined);
      assert.deepEqual(
        readdirSync(scratch).filter((n) => n.startsWith("acpx-prompt-")),
        [],
      );
      assert.equal(await waitDead(Number(readFileSync(pidFile, "utf8"))), true);
    } finally {
      if (savedTmp === undefined) delete process.env.TMPDIR;
      else process.env.TMPDIR = savedTmp;
    }
  });

  it("removes the prompt dir and kills acpx when the signal aborts", async () => {
    const scratch = mkdtempSync(join(tmpdir(), "acpx-tmp-"));
    const savedTmp = process.env.TMPDIR;
    process.env.TMPDIR = scratch;
    try {
      installShim(`echo $$ > ${pidFile}; exec sleep ${SLOW_SECONDS}`);
      const controller = new AbortController();
      setTimeout(() => controller.abort(), SHORT_TIMEOUT_MS);
      const stream = streamAcpxClaudePrompt({
        workspace: "/tmp",
        sessionName: "desk",
        prompt: "hello",
        systemPrompt: "sys",
        signal: controller.signal,
      });
      const started = Date.now();
      await assert.rejects(async () => {
        for await (const _chunk of stream) {
          // drain until the aborted child closes
        }
      }, /aborted|exited/);
      assert.ok(Date.now() - started < MAX_ABORT_MS);
      assert.deepEqual(
        readdirSync(scratch).filter((n) => n.startsWith("acpx-prompt-")),
        [],
      );
      assert.equal(await waitDead(Number(readFileSync(pidFile, "utf8"))), true);
    } finally {
      if (savedTmp === undefined) delete process.env.TMPDIR;
      else process.env.TMPDIR = savedTmp;
    }
  });
});
