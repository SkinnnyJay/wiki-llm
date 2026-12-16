import assert from "node:assert/strict";
import test from "node:test";
import type { WikiPreflight } from "@/lib/wiki-preflight";
import { chatGateFor, preflightForClient } from "@/lib/wiki-preflight";
import type { SkillsState } from "@/types/desk";

function preflight(skills: SkillsState): WikiPreflight {
  return {
    skills,
    skillsResolvedFrom: skills.status === "ready" ? "env" : null,
    vaultPath: "/repo/llm-wiki",
    vaultSetup: "ready",
    llmWikiBinPath: skills.pluginRoot
      ? `${skills.pluginRoot}/bin/llm-wiki`
      : null,
    llmWikiBinExists: skills.status === "ready",
    issues: [],
  };
}

function withSkipGate<T>(value: "1" | undefined, run: () => T): T {
  const previous = process.env.ACP_WEB_SKIP_SKILL_CHECK;
  if (value === undefined) {
    delete process.env.ACP_WEB_SKIP_SKILL_CHECK;
  } else {
    process.env.ACP_WEB_SKIP_SKILL_CHECK = value;
  }
  try {
    return run();
  } finally {
    if (previous === undefined) {
      delete process.env.ACP_WEB_SKIP_SKILL_CHECK;
    } else {
      process.env.ACP_WEB_SKIP_SKILL_CHECK = previous;
    }
  }
}

const READY = preflight({
  status: "ready",
  pluginRoot: "/plugin",
  names: ["wiki-setup", "wiki-lint"],
});
const UNAVAILABLE = preflight({ status: "unavailable", pluginRoot: null });

test("allows chat when the skills tree resolved", () => {
  assert.equal(
    withSkipGate(undefined, () => chatGateFor(READY)),
    "allowed",
  );
  assert.equal(
    withSkipGate("1", () => chatGateFor(READY)),
    "allowed",
  );
});

test("blocks chat when skills are unavailable and the check is not skipped", () => {
  assert.equal(
    withSkipGate(undefined, () => chatGateFor(UNAVAILABLE)),
    "blocked",
  );
});

test("distinguishes a skipped skill check from a genuine ready state", () => {
  assert.equal(
    withSkipGate("1", () => chatGateFor(UNAVAILABLE)),
    "allowed_skipped_check",
  );
});

test("sends the resolved plugin root and skill names only when ready", () => {
  const client = withSkipGate(undefined, () => preflightForClient(READY));
  assert.deepEqual(client.skills, {
    status: "ready",
    pluginRoot: "/plugin",
    names: ["wiki-setup", "wiki-lint"],
  });
  assert.equal(client.chatGate, "allowed");

  const blocked = withSkipGate(undefined, () =>
    preflightForClient(UNAVAILABLE),
  );
  assert.deepEqual(blocked.skills, { status: "unavailable", pluginRoot: null });
  assert.equal(blocked.chatGate, "blocked");
});

test("truncates skill names for the client inside the ready branch", () => {
  const many = preflight({
    status: "ready",
    pluginRoot: "/plugin",
    names: Array.from({ length: 60 }, (_, i) => `skill-${i}`),
  });
  const client = withSkipGate(undefined, () => preflightForClient(many));

  assert.equal(client.skills.status, "ready");
  assert.equal(
    client.skills.status === "ready" ? client.skills.names.length : -1,
    48,
  );
});
