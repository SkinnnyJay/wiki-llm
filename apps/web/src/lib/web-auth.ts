import { createHash, createHmac, timingSafeEqual } from "node:crypto";
import {
  JSON_CONTENT_TYPE,
  LOOPBACK_HOST,
  SAME_ORIGIN,
  SESSION_COOKIE,
  SHA256,
  UTF8_ENCODING,
} from "@/lib/constants/http";

const SESSION_MAX_AGE_S = 86_400;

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
  const authed =
    (cookie !== "" && tokensEqual(cookie, sessionValue(expected))) ||
    (provided !== "" && tokensEqual(provided, expected));
  if (!authed) {
    return jsonError(
      HTTP_STATUS.UNAUTHORIZED,
      "Unauthorized",
      "Missing or invalid credentials. Load the desk page, or send Authorization: Bearer <ACP_WEB_TOKEN>.",
    );
  }

  return null;
}

/** Cookie value derived from the secret, so the secret itself never leaves the server. */
export function sessionValue(secret: string): string {
  return createHmac(SHA256, secret).update(SESSION_COOKIE).digest("hex");
}

function readCookie(req: Request, name: string): string {
  for (const part of (req.headers.get("cookie") ?? "").split(";")) {
    const [key, ...rest] = part.trim().split("=");
    if (key === name) return rest.join("=");
  }
  return "";
}

/**
 * Issue the session cookie. Requires loopback Host/Origin and rejects
 * cross-site fetches (Sec-Fetch-Site), so a foreign page cannot mint one.
 */
export function issueSession(req: Request): Response {
  const hostError = requireLoopbackHost(req);
  if (hostError) return hostError;
  const site = req.headers.get("sec-fetch-site");
  if (site && site !== SAME_ORIGIN && site !== "none") {
    return jsonError(HTTP_STATUS.FORBIDDEN, "Forbidden", "Cross-site request.");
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
      originOk = LOOPBACK_HOSTNAMES.has(
        new URL(origin).hostname.replace(/^\[|\]$/g, ""),
      );
    } catch {
      originOk = false;
    }
  }
  if (!host || !LOOPBACK_HOSTNAMES.has(host) || !originOk) {
    return jsonError(
      HTTP_STATUS.FORBIDDEN,
      "Forbidden",
      "Agent desk APIs only accept localhost Host and Origin (bind Next to 127.0.0.1).",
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
