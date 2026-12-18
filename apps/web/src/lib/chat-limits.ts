import { UTF8_ENCODING } from "@/lib/constants/http";

/** Largest accepted /api/chat request body, in bytes. */
export const MAX_BODY_BYTES = 262_144;
/** Largest accepted user prompt, in characters. */
export const MAX_PROMPT_CHARS = 65_536;
/** Chat turns allowed in flight at once; further requests get 429. */
export const MAX_CONCURRENT_CHATS = 2;

export type BodyRead =
  { ok: true; text: string } | { ok: false; reason: "too-large" };

/** Read a request body as text, stopping as soon as it exceeds `maxBytes`. */
export async function readBodyText(
  req: Request,
  maxBytes: number = MAX_BODY_BYTES,
): Promise<BodyRead> {
  const declared = Number(req.headers.get("content-length"));
  if (Number.isFinite(declared) && declared > maxBytes) {
    return { ok: false, reason: "too-large" };
  }
  if (!req.body) return { ok: true, text: "" };

  const reader = req.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    total += value.byteLength;
    if (total > maxBytes) {
      await reader.cancel();
      return { ok: false, reason: "too-large" };
    }
    chunks.push(value);
  }
  return { ok: true, text: Buffer.concat(chunks).toString(UTF8_ENCODING) };
}

let inFlight = 0;

/** Claim one chat slot; returns a release function, or null when full. */
export function tryAcquireChatSlot(
  limit: number = MAX_CONCURRENT_CHATS,
): (() => void) | null {
  if (inFlight >= limit) return null;
  inFlight += 1;
  let released = false;
  return () => {
    if (released) return;
    released = true;
    inFlight -= 1;
  };
}
