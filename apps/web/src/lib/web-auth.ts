import {
  createHash,
  createHmac,
  randomBytes,
  timingSafeEqual,
} from "node:crypto";
import {
  DESK_NONCE_HEADER,
  JSON_CONTENT_TYPE,
  LOOPBACK_HOST,
  SAME_ORIGIN,
  SAME_SITE_NONE,
  SESSION_COOKIE,
  SHA256,
  UTF8_ENCODING,
} from "@/lib/constants/http";

const SESSION_MAX_AGE_S = 86_400;

export { DESK_NONCE_HEADER };

const NONCE_BYTES = 32;
const NONCE_KEY = Symbol.for("wiki-llm.desk-nonce");

/**
 * Per-process nonce rendered into the desk page and echoed by the page's
 * session request. A foreign origin cannot read the page (same-origin
 * policy), so it cannot mint a session. Held on globalThis so the page and
 * the API routes share one value even when Next bundles them separately.
 */
export function deskNonce(): string {
  const store = globalThis as unknown as Record<symbol, string | undefined>;
  store[NONCE_KEY] ??= randomBytes(NONCE_BYTES).toString("hex");
  return store[NONCE_KEY];
}

const HTTP_STATUS = {
  OK: 200,
  UNAUTHORIZED: 401,
  FORBIDDEN: 403,
  SERVICE_UNAVAILABLE: 503,
} as const;

/**
 * Require auth on Agent desk API routes. `ACP_WEB_TOKEN` stays server-side.
 * Accepted credentials, compared via SHA-256 digests + timingSafeEqual:
 * - the httpOnly session cookie issued by `POST /api/session` (browser UI);
 * - `Authorization: Bearer <token>` or `X-ACP-Web-Token` (scripts and curl).
 */
export function requireWebToken(req: Request): Response | null {
  const hostError = requireLoopbackHost(req);
  if (hostError) return hostError;

  const expected = process.env.ACP_WEB_TOKEN?.trim() ?? "";
  if (!expected) {
    return jsonError(
      HTTP_STATUS.SERVICE_UNAVAILABLE,
      "ACP_WEB_TOKEN is not configured",
      "Set ACP_WEB_TOKEN in apps/web/.env.local (localhost-only Agent desk).",
    );
  }

  const provided = extractProvidedToken(req);
  const cookie = readCookie(req, SESSION_COOKIE);
  const tokenOk = provided !== "" && tokensEqual(provided, expected);
  const cookieOk = !tokenOk && validSession(cookie, expected);
  if (cookieOk) {
    const site = req.headers.get(FETCH_SITE_HEADER);
    if (site !== SAME_ORIGIN && site !== SAME_SITE_NONE) {
      return jsonError(
        HTTP_STATUS.FORBIDDEN,
        FORBIDDEN_LABEL,
        "Cookie auth requires a same-origin request.",
      );
    }
  }
  if (!tokenOk && !cookieOk) {
    return jsonError(
      HTTP_STATUS.UNAUTHORIZED,
      "Unauthorized",
      "Missing or invalid credentials. Load the desk page, or send Authorization: Bearer <ACP_WEB_TOKEN>.",
    );
  }

  return null;
}

const FETCH_SITE_HEADER = "sec-fetch-site";
const FORBIDDEN_LABEL = "Forbidden";
const MS_PER_S = 1000;
const nowSeconds = () => Math.floor(Date.now() / MS_PER_S);
const COOKIE_SEPARATOR = ".";

/** Cookie value `exp.HMAC(secret, exp)`; the secret itself never leaves the server. */
export function sessionValue(
  secret: string,
  exp = nowSeconds() + SESSION_MAX_AGE_S,
): string {
  const mac = createHmac(SHA256, secret).update(String(exp)).digest("hex");
  return `${exp}${COOKIE_SEPARATOR}${mac}`;
}

function validSession(cookie: string, secret: string): boolean {
  const [exp, mac, ...extra] = cookie.split(COOKIE_SEPARATOR);
  if (!exp || !mac || extra.length > 0 || !/^\d{1,12}$/.test(exp)) return false;
  if (Number(exp) <= nowSeconds()) return false;
  return tokensEqual(cookie, sessionValue(secret, Number(exp)));
}

function readCookie(req: Request, name: string): string {
  for (const part of (req.headers.get("cookie") ?? "").split(";")) {
    const [key, ...rest] = part.trim().split("=");
    if (key === name) return rest.join("=");
  }
  return "";
}

/**
 * Issue the session cookie. Requires loopback Host/Origin, the page nonce
 * (see deskNonce) and, when sent, a same-origin Sec-Fetch-Site.
 */
export function issueSession(req: Request): Response {
  const hostError = requireLoopbackHost(req);
  if (hostError) return hostError;
  const site = req.headers.get(FETCH_SITE_HEADER);
  if (site && site !== SAME_ORIGIN && site !== SAME_SITE_NONE) {
    return jsonError(
      HTTP_STATUS.FORBIDDEN,
      FORBIDDEN_LABEL,
      "Cross-site request.",
    );
  }
  const nonce = req.headers.get(DESK_NONCE_HEADER) ?? "";
  if (!nonce || !tokensEqual(nonce, deskNonce())) {
    return jsonError(
      HTTP_STATUS.FORBIDDEN,
      FORBIDDEN_LABEL,
      "Missing page nonce.",
    );
  }
  const secret = process.env.ACP_WEB_TOKEN?.trim() ?? "";
  if (!secret) {
    return jsonError(
      HTTP_STATUS.SERVICE_UNAVAILABLE,
      "ACP_WEB_TOKEN is not configured",
      "Set ACP_WEB_TOKEN in apps/web/.env.local (localhost-only Agent desk).",
    );
  }
  return new Response(JSON.stringify({ ok: true }), {
    status: HTTP_STATUS.OK,
    headers: {
      "content-type": JSON_CONTENT_TYPE,
      "set-cookie": `${SESSION_COOKIE}=${sessionValue(secret)}; HttpOnly; SameSite=Strict; Path=/api; Max-Age=${SESSION_MAX_AGE_S}`,
    },
  });
}

const LOOPBACK_HOSTNAMES = new Set(["localhost", LOOPBACK_HOST, "::1"]);

function hostnameOf(hostPort: string): string {
  const trimmed = hostPort.trim().toLowerCase();
  const bracketed = /^\[([^\]]+)\]/.exec(trimmed);
  return bracketed?.[1] ?? trimmed.split(":")[0] ?? "";
}

/**
 * Fail closed unless the request's own Host (and Origin, when sent) is
 * loopback. X-Forwarded-Host is ignored: a rebound page can set it freely.
 */
export function requireLoopbackHost(req: Request): Response | null {
  const host = hostnameOf(req.headers.get("host") ?? "");
  let originOk = true;
  const origin = req.headers.get("origin");
  if (origin) {
    try {
      const url = new URL(origin);
      originOk =
        LOOPBACK_HOSTNAMES.has(url.hostname.replace(/^\[|\]$/g, "")) &&
        url.host.toLowerCase() ===
          (req.headers.get("host") ?? "").trim().toLowerCase();
    } catch {
      originOk = false;
    }
  }
  if (!host || !LOOPBACK_HOSTNAMES.has(host) || !originOk) {
    return jsonError(
      HTTP_STATUS.FORBIDDEN,
      FORBIDDEN_LABEL,
      "Agent desk APIs only accept localhost Host and a matching Origin (bind Next to 127.0.0.1).",
    );
  }
  return null;
}

function extractProvidedToken(req: Request): string {
  const headerToken = req.headers.get("x-acp-web-token")?.trim() ?? "";
  if (headerToken) return headerToken;

  const auth = req.headers.get("authorization")?.trim() ?? "";
  const match = /^Bearer\s+(.+)$/i.exec(auth);
  return match?.[1]?.trim() ?? "";
}

function tokensEqual(a: string, b: string): boolean {
  const ha = createHash(SHA256).update(a, UTF8_ENCODING).digest();
  const hb = createHash(SHA256).update(b, UTF8_ENCODING).digest();
  return ha.length === hb.length && timingSafeEqual(ha, hb);
}

function jsonError(status: number, error: string, detail: string): Response {
  return new Response(JSON.stringify({ error, detail }), {
    status,
    headers: { "content-type": JSON_CONTENT_TYPE },
  });
}
