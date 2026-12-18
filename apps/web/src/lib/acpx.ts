import { spawn } from "node:child_process";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";
import {
  APPROVE_ALL_MODE,
  CLOSE_EVENT,
  DATA_EVENT,
  DENY_ALL_MODE,
  IGNORE_STDIO,
  IGNORED_EVENT,
  PIPE_STDIO,
  TEXT_KIND,
  THINKING_EVENT,
  TOOL_CALL_EVENT,
} from "@/lib/constants/agent-protocol";
import { STATUS_ERROR } from "@/lib/constants/desk-status";
import { UTF8_ENCODING } from "@/lib/constants/http";
import {
  buildFullSystemPrompt,
  composeAcpxPromptFileBody,
} from "@/lib/system-prompt";
import { isObjectType, isString } from "@/lib/type-guards";
import type { WikiPreflight } from "@/lib/wiki-preflight";
import type { AcpxEvent, AcpxJsonEvent } from "@/types/acpx";
import type { AcpxPermissionMode } from "@/types/desk";
import { DEFAULT_ACPX_PERMISSION_MODE } from "@/types/desk";

const ACPX_STDERR_TAIL_CHARS = 32_768;

function npxBinary(): string {
  return process.platform === "win32" ? "npx.cmd" : "npx";
}

function acpxArgs(): string[] {
  const bin = process.env.ACP_ACPX_PACKAGE ?? "acpx@0.26.0";
  return [bin];
}

/**
 * acpx global permission flags (before subcommand). See `acpx --help`.
 * Default `approve-reads`: safer for vault work (auto-approve reads, prompt writes).
 * Set `ACP_ACPX_PERMISSION_MODE=approve-all` or `deny-all` to override.
 */
export function acpxPermissionFlags(): string[] {
  const mode = getAcpxPermissionMode(process.env.ACP_ACPX_PERMISSION_MODE);
  if (mode === APPROVE_ALL_MODE) return ["--approve-all"];
  if (mode === DENY_ALL_MODE) return ["--deny-all"];
  return ["--approve-reads"];
}

/** Map the environment value to ACP's supported permission vocabulary. */
export function getAcpxPermissionMode(
  value: string | undefined,
): AcpxPermissionMode {
  const mode = value?.trim().toLowerCase();
  if (mode === APPROVE_ALL_MODE) return mode;
  if (mode === DENY_ALL_MODE) return mode;
  return DEFAULT_ACPX_PERMISSION_MODE;
}

export function getWorkspaceDir(): string {
  const w = process.env.ACP_WORKSPACE?.trim();
  if (w) return w;
  return process.cwd();
}

const ENSURE_SESSION_TIMEOUT_MS = 120_000;
const KILL_SIGNAL = "SIGKILL";

/**
 * Ensure a named Claude (ACP) session exists for the workspace.
 * Async so a slow `npx` install never blocks the server; the child is killed
 * on timeout or when `signal` aborts.
 */
export function ensureClaudeSession(
  workspace: string,
  sessionName: string,
  options: { signal?: AbortSignal; timeoutMs?: number } = {},
): Promise<void> {
  const { signal, timeoutMs = ENSURE_SESSION_TIMEOUT_MS } = options;
  const args = [
    ...acpxArgs(),
    ...acpxPermissionFlags(),
    "--cwd",
    workspace,
    "claude",
    "sessions",
    "ensure",
    "--name",
    sessionName,
  ];
  return new Promise<void>((resolve, reject) => {
    if (signal?.aborted) {
      reject(new Error("acpx claude sessions ensure aborted"));
      return;
    }
    const child = spawn(npxBinary(), args, {
      env: process.env,
      stdio: [IGNORE_STDIO, PIPE_STDIO, PIPE_STDIO],
    });
    let output = "";
    const collect = (chunk: Buffer) => {
      output = `${output}${chunk.toString(UTF8_ENCODING)}`.slice(
        -ACPX_STDERR_TAIL_CHARS,
      );
    };
    child.stdout.on(DATA_EVENT, collect);
    child.stderr.on(DATA_EVENT, collect);

    let failure: Error | null = null;
    const stop = (error: Error) => {
      failure ??= error;
      child.kill(KILL_SIGNAL);
    };
    const timer = setTimeout(
      () => stop(new Error("acpx claude sessions ensure timed out")),
      timeoutMs,
    );
    const onAbort = () =>
      stop(new Error("acpx claude sessions ensure aborted"));
    signal?.addEventListener("abort", onAbort, { once: true });
    const cleanup = () => {
      clearTimeout(timer);
      signal?.removeEventListener("abort", onAbort);
    };

    child.on(STATUS_ERROR, (error) => {
      cleanup();
      reject(error);
    });
    child.on(CLOSE_EVENT, (code) => {
      cleanup();
      if (failure) {
        reject(failure);
      } else if (code === 0) {
        resolve();
      } else {
        reject(
          new Error(
            output.trim() ||
              `acpx claude sessions ensure failed (exit ${code ?? "unknown"})`,
          ),
        );
      }
    });
  });
}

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

/**
 * Stream assistant-facing text extracted from acpx NDJSON (`--format json`).
 * Prepends the Agent desk system prompt from `prompts/` (see `getSystemPromptForTurn`)
 * into the `--file` payload; acpx does not expose a separate `--system` flag.
 */
export async function* streamAcpxClaudePrompt(options: {
  workspace: string;
  sessionName: string;
  prompt: string;
  /** Override merged system prompt (e.g. tests); default loads from prompts/ */
  systemPrompt?: string;
  /** When set, avoids recomputing plugin/skills discovery for the same turn. */
  preflight?: WikiPreflight;
}): AsyncGenerator<string> {
  const { workspace, sessionName, prompt } = options;
  const system =
    options.systemPrompt !== undefined
      ? options.systemPrompt
      : buildFullSystemPrompt(workspace, options.preflight);
  const fileBody = composeAcpxPromptFileBody(system, prompt);
  const dir = await mkdtemp(join(tmpdir(), "acpx-prompt-"));
  const file = join(dir, "prompt.md");
  await writeFile(file, fileBody, UTF8_ENCODING);

  const args = [
    ...acpxArgs(),
    ...acpxPermissionFlags(),
    "--format",
    "json",
    "--cwd",
    workspace,
    "claude",
    "-s",
    sessionName,
    "--file",
    file,
  ];

  const child = spawn(npxBinary(), args, {
    env: process.env,
    stdio: [IGNORE_STDIO, PIPE_STDIO, PIPE_STDIO],
  });

  let stderrTail = "";
  child.stderr.setEncoding(UTF8_ENCODING);
  child.stderr.on(DATA_EVENT, (chunk: string) => {
    stderrTail = `${stderrTail}${chunk}`.slice(-ACPX_STDERR_TAIL_CHARS);
  });

  const rl = createInterface({ input: child.stdout });
  try {
    for await (const line of rl) {
      const rendered = renderAcpxEvent(parseAcpxLine(line));
      if (rendered) yield rendered;
    }
  } finally {
    rl.close();
  }

  const code = await new Promise<number>((resolve) => {
    child.on(CLOSE_EVENT, (c) => resolve(c ?? 0));
  });

  await rm(dir, { recursive: true, force: true });

  if (code !== 0) {
    const tail = stderrTail.trim();
    throw new Error(tail || `acpx exited with code ${code}`);
  }
}
