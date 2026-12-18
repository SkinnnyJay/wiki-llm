import assert from "node:assert/strict";
import test from "node:test";

import { readBodyText, tryAcquireChatSlot } from "@/lib/chat-limits";

function post(body: string, headers: Record<string, string> = {}): Request {
  return new Request("http://127.0.0.1:3000/api/chat", {
    method: "POST",
    body,
    headers,
  });
}

test("reads a body within the limit", async () => {
  assert.deepEqual(await readBodyText(post("hello"), 10), {
    ok: true,
    text: "hello",
  });
});

test("rejects a body over the limit", async () => {
  assert.deepEqual(await readBodyText(post("x".repeat(11)), 10), {
    ok: false,
    reason: "too-large",
  });
});

test("rejects early on a declared content-length over the limit", async () => {
  const req = post("x", { "content-length": "999999" });
  assert.deepEqual(await readBodyText(req, 10), {
    ok: false,
    reason: "too-large",
  });
});

test("refuses a chat slot beyond the limit and frees it on release", () => {
  const a = tryAcquireChatSlot(2);
  const b = tryAcquireChatSlot(2);
  assert.ok(a && b);
  assert.equal(tryAcquireChatSlot(2), null);
  a();
  a();
  const c = tryAcquireChatSlot(2);
  assert.ok(c);
  assert.equal(tryAcquireChatSlot(2), null);
  b();
  c();
  assert.ok(tryAcquireChatSlot(2));
});
