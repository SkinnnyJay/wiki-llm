/**
 * Loose typing for acpx NDJSON lines (`--format json`).
 * This is the RAW wire shape only: `ACP_ACPX_PACKAGE` defaults to `acpx@0.26.0`,
 * so fields are optional and `type` is not a reliable discriminant. Classify a
 * raw event into `AcpxEvent` before acting on it.
 * @see https://github.com/openclaw/acpx
 */
export type AcpxJsonEvent = {
  eventVersion?: number;
  sessionId?: string;
  requestId?: string;
  seq?: number;
  stream?: string;
  type?: string;
  delta?: string;
  text?: string;
  content?: unknown;
  title?: string;
  status?: string;
  [key: string]: unknown;
};

/**
 * Closed classification of one acpx line, keyed on `type` first so reasoning is
 * never mistaken for answer text.
 * - `text` — assistant answer text (renders verbatim)
 * - `thinking` — reasoning (renders with a `[thinking]` label)
 * - `tool_call` — tool activity (renders with a `[tool]` label)
 * - `raw` — passthrough for an unrecognized `type` or a non-JSON line, so a wire
 *   shape newer than this code still reaches the user instead of being dropped
 * - `ignored` — nothing displayable
 */
export type AcpxEvent =
  | { kind: "text"; text: string }
  | { kind: "thinking"; text: string }
  | { kind: "tool_call"; title: string; status: string | null }
  | { kind: "raw"; text: string }
  | { kind: "ignored" };
