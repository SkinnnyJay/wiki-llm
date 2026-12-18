import { createHash, timingSafeEqual } from "node:crypto";
import {
  JSON_CONTENT_TYPE,
  LOOPBACK_HOST,
  UTF8_ENCODING,
} from "@/lib/constants/http";

const HTTP_STATUS = {
  UNAUTHORIZED: 401,
  FORBIDDEN: 403,
  SERVICE_UNAVAILABLE: 503,
} as const;

/**
 * Require `ACP_WEB_TOKEN` on Agent desk API routes.
 * Compare via SHA-256 digests + timingSafeEqual (fixed-length buffers).
 *
 * Clients should send `Authorization: Bearer <token>` or `X-ACP-Web-Token: <token>`.
 * For the browser UI, set `NEXT_PUBLIC_ACP_WEB_TOKEN` to the same value
 * (localhost-only desk — treat the public token as visible to anyone who can
 * load the page; do not bind Next to a non-loopback address).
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
  if (!provided) {
    return jsonError(
      HTTP_STATUS.UNAUTHORIZED,
      "Unauthorized",
      "Missing token. Send Authorization: Bearer <ACP_WEB_TOKEN> or X-ACP-Web-Token.",
    );
  }

  if (!tokensEqual(provided, expected)) {
    return jsonError(
      HTTP_STATUS.UNAUTHORIZED,
      "Unauthorized",
      "Invalid ACP_WEB_TOKEN.",
    );
  }

  return null;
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
  const ha = createHash("sha256").update(a, UTF8_ENCODING).digest();
  const hb = createHash("sha256").update(b, UTF8_ENCODING).digest();
  return ha.length === hb.length && timingSafeEqual(ha, hb);
}

function jsonError(status: number, error: string, detail: string): Response {
  return new Response(JSON.stringify({ error, detail }), {
    status,
    headers: { "content-type": JSON_CONTENT_TYPE },
  });
}
