import assert from "node:assert/strict";
import test from "node:test";

import { MAX_BODY_BYTES, MAX_PROMPT_CHARS } from "@/lib/chat-limits";

const TOKEN = "route-test-token";
const HTTP_TOO_LARGE = 413;

function chat(body: string): Request {
  return new Request("http://127.0.0.1:3000/api/chat", {
    method: "POST",
    body,
    headers: {
      host: "127.0.0.1:3000",
      authorization: `Bearer ${TOKEN}`,
      "content-type": "application/json",
    },
  });
}

test("POST /api/chat answers 413 for an oversized body", async () => {
  process.env.ACP_WEB_TOKEN = TOKEN;
  const { POST } = await import("@/app/api/chat/route");
  const res = await POST(chat("x".repeat(MAX_BODY_BYTES + 1)));
  assert.equal(res.status, HTTP_TOO_LARGE);
});

test("POST /api/chat answers 413 for an over-long prompt", async () => {
  process.env.ACP_WEB_TOKEN = TOKEN;
  const { POST } = await import("@/app/api/chat/route");
  const text = "x".repeat(MAX_PROMPT_CHARS + 1);
  const body = JSON.stringify({
    sessionName: "desk",
    messages: [{ role: "user", parts: [{ type: "text", text }] }],
  });
  const res = await POST(chat(body));
  assert.equal(res.status, HTTP_TOO_LARGE);
});

test("POST /api/chat rejects a non-JSON content type (text/plain CSRF)", async () => {
  process.env.ACP_WEB_TOKEN = TOKEN;
  const { POST } = await import("@/app/api/chat/route");
  const req = new Request("http://127.0.0.1:3000/api/chat", {
    method: "POST",
    body: "{}",
    headers: {
      host: "127.0.0.1:3000",
      authorization: `Bearer ${TOKEN}`,
      "content-type": "text/plain",
    },
  });
  const res = await POST(req);
  assert.equal(res.status, 415);
});
