import assert from "node:assert/strict";
import { afterEach, beforeEach, describe, it } from "node:test";
import {
  issueSession,
  requireLoopbackHost,
  requireWebToken,
  sessionValue,
} from "./web-auth";

const TOKEN = "test-token";
const HTTP_FORBIDDEN = 403;
const HTTP_UNAUTHORIZED = 401;
const HTTP_OK = 200;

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

describe("session cookie auth", () => {
  let saved: string | undefined;
  beforeEach(() => {
    saved = process.env.ACP_WEB_TOKEN;
    process.env.ACP_WEB_TOKEN = TOKEN;
  });
  afterEach(() => {
    if (saved === undefined) delete process.env.ACP_WEB_TOKEN;
    else process.env.ACP_WEB_TOKEN = saved;
  });

  it("rejects a request with no credentials", () => {
    const res = requireWebToken(makeRequest({ host: "localhost:3000" }));
    assert.equal(res?.status, HTTP_UNAUTHORIZED);
  });

  it("rejects a forged session cookie", () => {
    const res = requireWebToken(
      makeRequest({
        host: "localhost:3000",
        cookie: "acp_web_session=not-the-session",
      }),
    );
    assert.equal(res?.status, HTTP_UNAUTHORIZED);
  });

  it("accepts the cookie issued by issueSession, without exposing the token", () => {
    const issued = issueSession(
      makeRequest({ host: "localhost:3000", "sec-fetch-site": "same-origin" }),
    );
    assert.equal(issued.status, HTTP_OK);
    const setCookie = issued.headers.get("set-cookie") ?? "";
    assert.match(setCookie, /HttpOnly/);
    assert.match(setCookie, /SameSite=Strict/);
    assert.ok(!setCookie.includes(TOKEN));
    const cookie = setCookie.split(";")[0] ?? "";
    assert.equal(cookie, `acp_web_session=${sessionValue(TOKEN)}`);
    const res = requireWebToken(
      makeRequest({ host: "localhost:3000", cookie }),
    );
    assert.equal(res, null);
  });

  it("refuses to issue a session for a cross-site or foreign-host request", () => {
    const cross = issueSession(
      makeRequest({ host: "localhost:3000", "sec-fetch-site": "cross-site" }),
    );
    assert.equal(cross.status, HTTP_FORBIDDEN);
    const foreign = issueSession(makeRequest({ host: "evil.com:3000" }));
    assert.equal(foreign.status, HTTP_FORBIDDEN);
  });
});
