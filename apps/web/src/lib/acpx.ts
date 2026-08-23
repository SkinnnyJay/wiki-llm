import { spawn, spawnSync } from "node:child_process";
import { createInterface } from "node:readline";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import type { AcpxEvent, AcpxJsonEvent } from "@/types/acpx";
import type { AcpxPermissionMode } from "@/types/desk";
import { DEFAULT_ACPX_PERMISSION_MODE } from "@/types/desk";
import { buildFullSystemPrompt, composeAcpxPromptFileBody } from "@/lib/system-prompt";
import type { WikiPreflight } from "@/lib/wiki-preflight";

const ACPX_STDERR_TAIL_CHARS = 32_768;

function npxBinary(): string {
  return process.platform === "win32" ? "npx.cmd" : "npx";
}

function acpxArgs(): string[] {
  const bin = process.env.ACP_ACPX_PACKAGE ?? "acpx@latest";
  return [bin];
}

/**
 * acpx global permission flags (before subcommand). See `acpx --help`.
 * Default `approve-reads`: safer for vault work (auto-approve reads, prompt writes).
 * Set `ACP_ACPX_PERMISSION_MODE=approve-all` or `deny-all` to override.
 */
export function acpxPermissionFlags(): string[] {
  const mode = getAcpxPermissionMode(process.env.ACP_ACPX_PERMISSION_MODE);
  if (mode === "approve-all") return ["--approve-all"];
  if (mode === "deny-all") return ["--deny-all"];
  return ["--approve-reads"];
}

/** Map the environment value to ACP's supported permission vocabulary. */
export function getAcpxPermissionMode(value: string | undefined): AcpxPermissionMode {
  const mode = value?.trim().toLowerCase();
  if (mode === "approve-all") return mode;
  if (mode === "deny-all") return mode;
  return DEFAULT_ACPX_PERMISSION_MODE;
}

export function getWorkspaceDir(): string {
  const w = process.env.ACP_WORKSPACE?.trim();
  if (w) return w;
  return process.cwd();
}

/**
 * Ensure a named Claude (ACP) session exists for the workspace.
 */
export function ensureClaudeSession(workspace: string, sessionName: string): void {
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
  const r = spawnSync(npxBinary(), args, {
    encoding: "utf8",
    env: process.env,
  });
  if (r.status !== 0) {
    const err = (r.stderr || r.stdout || "").trim();
    throw new Error(
      err || `acpx claude sessions ensure failed (exit ${r.status ?? "unknown"})`,
    );
  }
}

/** Text payload of a raw event, regardless of what the event means. */
function eventText(event: AcpxJsonEvent): string {
  if (typeof event.delta === "string" && event.delta.length > 0) {
    return event.delta;
  }
  if (typeof event.text === "string" && event.text.length > 0) {
    return event.text;
  }
  const content = event.content;
  if (typeof content === "string") return content;
  if (Array.isArray(content)) {
    const parts: string[] = [];
    for (const part of content) {
      if (part && typeof part === "object" && "text" in part) {
        const p = part as { text?: unknown };
        if (typeof p.text === "string") parts.push(p.text);
      }
    }
    return parts.join("");
  }
  return "";
}

/**
 * Classify a raw acpx event. `type` is inspected FIRST so a thinking event is
 * never emitted as answer text, and an unrecognized `type` falls through to
 * `raw` passthrough rather than being dropped.
 */
export function classifyAcpxEvent(event: AcpxJsonEvent): AcpxEvent {
  switch (event.type) {
    case "thinking": {
      const text = eventText(event);
      return text ? { kind: "thinking", text } : { kind: "ignored" };
    }
    case "tool_call": {
      const title = typeof event.title === "string" ? event.title : "";
      if (title) {
        return {
          kind: "tool_call",
          title,
          status: typeof event.status === "string" ? event.status : null,
        };
      }
      const text = eventText(event);
      return text ? { kind: "raw", text } : { kind: "ignored" };
    }
    case undefined:
    case "text": {
      const text = eventText(event);
      return text ? { kind: "text", text } : { kind: "ignored" };
    }
    default: {
      const text = eventText(event);
      return text ? { kind: "raw", text } : { kind: "ignored" };
    }
  }
}

function isJsonObject(value: unknown): value is AcpxJsonEvent {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

/** Classify one NDJSON line; unparseable lines pass through as `raw`. */
export function parseAcpxLine(line: string): AcpxEvent {
  const trimmed = line.trim();
  if (!trimmed) return { kind: "ignored" };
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
    case "text":
    case "raw":
      return event.text;
    case "thinking":
      return `\n[thinking] ${event.text}\n`;
    case "tool_call":
      return `\n[tool] ${event.title}${event.status ? ` (${event.status})` : ""}\n`;
    case "ignored":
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
  await writeFile(file, fileBody, "utf8");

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
    stdio: ["ignore", "pipe", "pipe"],
  });

  let stderrTail = "";
  child.stderr.setEncoding("utf8");
  child.stderr.on("data", (chunk: string) => {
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
    child.on("close", (c) => resolve(c ?? 0));
  });

  await rm(dir, { recursive: true, force: true });

  if (code !== 0) {
    const tail = stderrTail.trim();
    throw new Error(
      tail || `acpx exited with code ${code}`,
    );
  }
}
