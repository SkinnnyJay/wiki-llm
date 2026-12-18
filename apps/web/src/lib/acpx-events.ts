import {
  IGNORED_EVENT,
  TEXT_KIND,
  THINKING_EVENT,
  TOOL_CALL_EVENT,
} from "@/lib/constants/agent-protocol";
import { isObjectType, isString } from "@/lib/type-guards";
import type { AcpxEvent, AcpxJsonEvent } from "@/types/acpx";

/** Text payload of a raw event, regardless of what the event means. */
function eventText(event: AcpxJsonEvent): string {
  if (isString(event.delta) && event.delta.length > 0) {
    return event.delta;
  }
  if (isString(event.text) && event.text.length > 0) {
    return event.text;
  }
  return contentText(event.content);
}

function contentText(content: unknown): string {
  if (isString(content)) return content;
  if (!Array.isArray(content)) return "";
  return content.map(partText).join("");
}

function partText(part: unknown): string {
  if (!part || !isObjectType(part) || !(TEXT_KIND in part)) return "";
  const { text } = part as { text?: unknown };
  return isString(text) ? text : "";
}

/**
 * Classify a raw acpx event. `type` is inspected FIRST so a thinking event is
 * never emitted as answer text, and an unrecognized `type` falls through to
 * `raw` passthrough rather than being dropped.
 */
export function classifyAcpxEvent(event: AcpxJsonEvent): AcpxEvent {
  switch (event.type) {
    case THINKING_EVENT:
      return textEvent(THINKING_EVENT, event);
    case TOOL_CALL_EVENT:
      return toolCallEvent(event);
    case undefined:
    case TEXT_KIND:
      return textEvent(TEXT_KIND, event);
    default:
      return textEvent("raw", event);
  }
}

function textEvent(
  kind: "thinking" | "text" | "raw",
  event: AcpxJsonEvent,
): AcpxEvent {
  const text = eventText(event);
  return text ? { kind, text } : { kind: IGNORED_EVENT };
}

function toolCallEvent(event: AcpxJsonEvent): AcpxEvent {
  const title = isString(event.title) ? event.title : "";
  if (!title) return textEvent("raw", event);
  return {
    kind: TOOL_CALL_EVENT,
    title,
    status: isString(event.status) ? event.status : null,
  };
}

function isJsonObject(value: unknown): value is AcpxJsonEvent {
  return Boolean(value) && isObjectType(value) && !Array.isArray(value);
}

/** Classify one NDJSON line; unparseable lines pass through as `raw`. */
export function parseAcpxLine(line: string): AcpxEvent {
  const trimmed = line.trim();
  if (!trimmed) return { kind: IGNORED_EVENT };
  let parsed: unknown;
  try {
    parsed = JSON.parse(trimmed);
  } catch {
    return { kind: "raw", text: `\n${trimmed}\n` };
  }
  if (!isJsonObject(parsed)) return { kind: "raw", text: `\n${trimmed}\n` };
  return classifyAcpxEvent(parsed);
}

/** Display string for a classified event, or `null` when there is nothing to show. */
export function renderAcpxEvent(event: AcpxEvent): string | null {
  switch (event.kind) {
    case TEXT_KIND:
    case "raw":
      return event.text;
    case THINKING_EVENT:
      return `\n[thinking] ${event.text}\n`;
    case TOOL_CALL_EVENT:
      return `\n[tool] ${event.title}${event.status ? ` (${event.status})` : ""}\n`;
    case IGNORED_EVENT:
      return null;
  }
}
