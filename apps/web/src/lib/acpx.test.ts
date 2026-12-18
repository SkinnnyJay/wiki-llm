import assert from "node:assert/strict";
import test from "node:test";

import {
  acpxEnv,
  classifyAcpxEvent,
  getAcpxPermissionMode,
  parseAcpxLine,
  renderAcpxEvent,
} from "@/lib/acpx";
import type { AcpxJsonEvent } from "@/types/acpx";

function render(event: AcpxJsonEvent): string | null {
  return renderAcpxEvent(classifyAcpxEvent(event));
}

test("normalizes ACP permission modes to the supported domain values", () => {
  assert.equal(getAcpxPermissionMode(undefined), "approve-reads");
  assert.equal(getAcpxPermissionMode("approve-all"), "approve-all");
  assert.equal(getAcpxPermissionMode("DENY-ALL"), "deny-all");
});

test("fails closed to read approval for an unsupported ACP permission mode", () => {
  assert.equal(getAcpxPermissionMode("unsafe-everything"), "approve-reads");
});

test("labels reasoning instead of streaming it as answer text", () => {
  assert.deepEqual(classifyAcpxEvent({ type: "thinking", text: "x" }), {
    kind: "thinking",
    text: "x",
  });
  assert.equal(render({ type: "thinking", text: "x" }), "\n[thinking] x\n");
});

test("classifies a tool call by type even when it also carries a delta", () => {
  assert.deepEqual(
    classifyAcpxEvent({
      type: "tool_call",
      title: "Read",
      status: "ok",
      delta: "x",
    }),
    { kind: "tool_call", title: "Read", status: "ok" },
  );
  assert.equal(
    render({ type: "tool_call", title: "Read", status: "ok", delta: "x" }),
    "\n[tool] Read (ok)\n",
  );
});

test("streams an untyped delta as answer text", () => {
  assert.deepEqual(classifyAcpxEvent({ delta: "a" }), {
    kind: "text",
    text: "a",
  });
  assert.equal(render({ delta: "a" }), "a");
});

test("joins array content parts into one answer chunk", () => {
  assert.equal(render({ content: [{ text: "a" }, { text: "b" }] }), "ab");
});

test("accepts string content as answer text", () => {
  assert.equal(render({ content: "a" }), "a");
});

test("ignores an event with no displayable payload", () => {
  assert.deepEqual(classifyAcpxEvent({}), { kind: "ignored" });
  assert.equal(render({}), null);
});

test("passes an unrecognized event type through instead of dropping it", () => {
  assert.deepEqual(
    classifyAcpxEvent({ type: "some_future_event", delta: "a" }),
    {
      kind: "raw",
      text: "a",
    },
  );
  assert.equal(render({ type: "some_future_event", delta: "a" }), "a");
});

test("passes a non-JSON acpx line through as raw output", () => {
  const event = parseAcpxLine("npm warn exec ignoring workspace");
  assert.deepEqual(event, {
    kind: "raw",
    text: "\nnpm warn exec ignoring workspace\n",
  });
  assert.equal(renderAcpxEvent(event), "\nnpm warn exec ignoring workspace\n");
});

test("ignores a blank acpx line", () => {
  assert.deepEqual(parseAcpxLine("   "), { kind: "ignored" });
});

test("acpxEnv passes provider and system vars but not web-desk secrets", () => {
  const env = acpxEnv({
    PATH: "/bin",
    HOME: "/h",
    ANTHROPIC_API_KEY: "a",
    OPENAI_API_KEY: "o",
    ACP_WEB_TOKEN: "secret",
    ACP_WEB_SKIP_SKILL_CHECK: "1",
    AWS_SECRET_ACCESS_KEY: "x",
  });
  assert.deepEqual(Object.keys(env).sort(), [
    "ANTHROPIC_API_KEY",
    "HOME",
    "OPENAI_API_KEY",
    "PATH",
  ]);
});
