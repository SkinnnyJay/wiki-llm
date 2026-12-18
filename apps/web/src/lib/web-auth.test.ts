import assert from "node:assert/strict";
import { afterEach, beforeEach, describe, it } from "node:test";
import { requireLoopbackHost, requireWebToken } from "./web-auth";

const TOKEN = "test-token";
const HTTP_FORBIDDEN = 403;

function makeRequest(headers: Record<string, string>): Request {
  return new Request("http://127.0.0.1:3000/api/chat", {
    method: "POST",
    headers,
  });
}

describe("requireLoopbackHost", () => {
  it("accepts a loopback Host", () => {
    assert.equal(
      requireLoopbackHost(makeRequest({ host: "localhost:3000" })),
      null,
    );
  });

  it("rejects a foreign Host even when X-Forwarded-Host claims localhost", () => {
    const res = requireLoopbackHost(
      makeRequest({ host: "evil.com:3000", "x-forwarded-host": "localhost" }),
    );
    assert.equal(res?.status, HTTP_FORBIDDEN);
  });

  it("rejects a non-loopback Origin", () => {
    const res = requireLoopbackHost(
      makeRequest({ host: "localhost:3000", origin: "http://evil.com:3000" }),
    );
    assert.equal(res?.status, HTTP_FORBIDDEN);
  });

  it("accepts a loopback Origin", () => {
    const res = requireLoopbackHost(
      makeRequest({ host: "127.0.0.1:3000", origin: "http://127.0.0.1:3000" }),
    );
    assert.equal(res, null);
  });
});

describe("requireWebToken", () => {
  let saved: string | undefined;
  beforeEach(() => {
    saved = process.env.ACP_WEB_TOKEN;
    process.env.ACP_WEB_TOKEN = TOKEN;
  });
  afterEach(() => {
    if (saved === undefined) delete process.env.ACP_WEB_TOKEN;
    else process.env.ACP_WEB_TOKEN = saved;
  });

  it("passes with a valid bearer token on loopback", () => {
    const req = makeRequest({
      host: "localhost:3000",
      authorization: `Bearer ${TOKEN}`,
    });
    assert.equal(requireWebToken(req), null);
  });
});
