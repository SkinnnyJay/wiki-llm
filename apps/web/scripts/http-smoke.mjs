import { spawn } from "node:child_process";
import { request as httpRequest } from "node:http";
import { createServer } from "node:net";
import { join } from "node:path";
import {
  CHAT_API_PATH,
  CLOSE_EVENT,
  CONFIG_API_PATH,
  DATA_EVENT,
  DESK_NONCE_HEADER,
  ERROR_EVENT,
  isString,
  JSON_CONTENT_TYPE,
  LOOPBACK_HOST,
  PIPE_STDIO,
  POST_METHOD,
  SERVER_COMMAND,
  SESSION_API_PATH,
  TEXT_KIND,
  USER_ROLE,
} from "./constants.mjs";

const SERVER_READY_TIMEOUT_MS = 30_000;
const READY_POLL_MS = 200;
const EXIT_TIMEOUT_MS = 5_000;
const HTTP_OK = 200;
const HTTP_BAD_REQUEST = 400;
const HTTP_UNAUTHORIZED = 401;
const HTTP_FORBIDDEN = 403;

async function availablePort() {
  const server = createServer();
  await new Promise((resolve, reject) => {
    server.once(ERROR_EVENT, reject);
    server.listen(0, LOOPBACK_HOST, resolve);
  });
  const address = server.address();
  await new Promise((resolve, reject) =>
    server.close((error) => (error ? reject(error) : resolve())),
  );
  if (!address || isString(address)) {
    throw new Error(
      "Could not reserve a loopback port for the HTTP smoke test.",
    );
  }
  return String(address.port);
}

const port = process.env.ACP_WEB_SMOKE_PORT ?? (await availablePort());
const token = "wiki-llm-http-smoke-token";
const baseUrl = `http://127.0.0.1:${port}`;

const child = spawn(
  process.execPath,
  [
    join(process.cwd(), "node_modules/next/dist/bin/next"),
    SERVER_COMMAND,
    "--hostname",
    LOOPBACK_HOST,
    "--port",
    port,
  ],
  {
    env: {
      ...process.env,
      ACP_WEB_TOKEN: token,
      ACP_WORKSPACE: join(process.cwd(), "../.."),
    },
    stdio: ["ignore", PIPE_STDIO, PIPE_STDIO],
  },
);

let output = "";
child.stdout.on(DATA_EVENT, (chunk) => {
  output += chunk;
});
child.stderr.on(DATA_EVENT, (chunk) => {
  output += chunk;
});

async function waitForServer() {
  const deadline = Date.now() + SERVER_READY_TIMEOUT_MS;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(`${baseUrl}/api/config`);
      if (response.status === HTTP_UNAUTHORIZED) return;
    } catch {
      // The server is still starting.
    }
    await new Promise((resolve) => setTimeout(resolve, READY_POLL_MS));
  }
  throw new Error(`Agent desk did not start within 30 seconds.\n${output}`);
}

async function assertStatus(path, options, expected) {
  const response = await fetch(`${baseUrl}${path}`, options);
  if (response.status !== expected) {
    throw new Error(
      `${options?.method ?? "GET"} ${path}: expected ${expected}, got ${response.status}: ${await response.text()}\n${output}`,
    );
  }
}

async function assertRejectedHost() {
  const response = await new Promise((resolve, reject) => {
    const request = httpRequest(
      `${baseUrl}/api/config`,
      {
        headers: {
          Authorization: `Bearer ${token}`,
          Host: "example.com",
        },
      },
      resolve,
    );
    request.once(ERROR_EVENT, reject);
    request.end();
  });
  if (response.statusCode !== HTTP_FORBIDDEN) {
    throw new Error(
      `GET /api/config with a non-loopback Host: expected 403, got ${response.statusCode}`,
    );
  }
  response.resume();
}

async function stopServer() {
  if (child.exitCode !== null) return;
  const closed = new Promise((resolve) =>
    child.once(CLOSE_EVENT, () => resolve(true)),
  );
  child.kill("SIGTERM");
  const stopped = await Promise.race([
    closed,
    new Promise((resolve) => setTimeout(() => resolve(false), EXIT_TIMEOUT_MS)),
  ]);
  if (!stopped && child.exitCode === null) {
    const forcedClosed = new Promise((resolve) =>
      child.once(CLOSE_EVENT, () => resolve()),
    );
    child.kill("SIGKILL");
    await forcedClosed;
  }
}

try {
  await waitForServer();
  await assertStatus(CONFIG_API_PATH, undefined, HTTP_UNAUTHORIZED);
  await assertStatus(
    CONFIG_API_PATH,
    { headers: { Authorization: `Bearer ${token}` } },
    HTTP_OK,
  );
  await assertRejectedHost();
  await assertStatus(SESSION_API_PATH, { method: POST_METHOD }, HTTP_FORBIDDEN);
  const page = await (await fetch(`${baseUrl}/`)).text();
  const nonce = /nonce\\?":\\?"([0-9a-f]{64})/.exec(page)?.[1] ?? "";
  if (!nonce) throw new Error("Desk page did not embed the session nonce.");
  const session = await fetch(`${baseUrl}${SESSION_API_PATH}`, {
    method: POST_METHOD,
    headers: { [DESK_NONCE_HEADER]: nonce },
  });
  const cookie = session.headers.get("set-cookie")?.split(";")[0] ?? "";
  if (session.status !== HTTP_OK || cookie.includes(token)) {
    throw new Error(`POST /api/session: unexpected ${session.status}`);
  }
  const sameOrigin = { cookie, "sec-fetch-site": "same-origin" };
  await assertStatus(CONFIG_API_PATH, { headers: sameOrigin }, HTTP_OK);
  await assertStatus(CONFIG_API_PATH, { headers: { cookie } }, HTTP_FORBIDDEN);
  await assertStatus(
    CHAT_API_PATH,
    {
      method: POST_METHOD,
      headers: {
        Authorization: `Bearer ${token}`,
        "content-type": JSON_CONTENT_TYPE,
      },
      body: "{}",
    },
    HTTP_BAD_REQUEST,
  );
  await assertStatus(
    CHAT_API_PATH,
    {
      method: POST_METHOD,
      headers: {
        Authorization: `Bearer ${token}`,
        "content-type": JSON_CONTENT_TYPE,
      },
      body: "null",
    },
    HTTP_BAD_REQUEST,
  );
  await assertStatus(
    CHAT_API_PATH,
    {
      method: POST_METHOD,
      headers: {
        Authorization: `Bearer ${token}`,
        "content-type": JSON_CONTENT_TYPE,
      },
      body: JSON.stringify({ messages: [null] }),
    },
    HTTP_BAD_REQUEST,
  );
  await assertStatus(
    CHAT_API_PATH,
    {
      method: POST_METHOD,
      headers: {
        Authorization: `Bearer ${token}`,
        "content-type": JSON_CONTENT_TYPE,
      },
      body: JSON.stringify({
        messages: [
          { role: USER_ROLE, parts: [{ type: TEXT_KIND, text: "hello" }] },
        ],
        sessionName: 7,
      }),
    },
    HTTP_BAD_REQUEST,
  );
  await assertStatus(
    CHAT_API_PATH,
    {
      method: POST_METHOD,
      headers: {
        Authorization: `Bearer ${token}`,
        "content-type": JSON_CONTENT_TYPE,
      },
      body: "{",
    },
    HTTP_BAD_REQUEST,
  );
  console.log("Agent desk HTTP smoke: OK");
} finally {
  await stopServer();
}
