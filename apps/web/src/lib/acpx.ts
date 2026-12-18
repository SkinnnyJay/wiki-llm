import { type ChildProcess, spawn } from "node:child_process";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { parseAcpxLine, renderAcpxEvent } from "@/lib/acpx-events";
import {
  ABORT_EVENT,
  APPROVE_ALL_MODE,
  CLOSE_EVENT,
  DATA_EVENT,
  DENY_ALL_MODE,
  IGNORE_STDIO,
  PIPE_STDIO,
} from "@/lib/constants/agent-protocol";
import { STATUS_ERROR } from "@/lib/constants/desk-status";
import { UTF8_ENCODING } from "@/lib/constants/http";
import {
  buildFullSystemPrompt,
  composeAcpxPromptFileBody,
} from "@/lib/system-prompt";
import type { WikiPreflight } from "@/lib/wiki-preflight";
import type { AcpxPermissionMode } from "@/types/desk";
import { DEFAULT_ACPX_PERMISSION_MODE } from "@/types/desk";

export {
  classifyAcpxEvent,
  parseAcpxLine,
  renderAcpxEvent,
} from "@/lib/acpx-events";

const ACPX_STDERR_TAIL_CHARS = 32_768;

const ENV_ALLOWED_NAMES = new Set([
  "PATH",
  "HOME",
  "USER",
  "LOGNAME",
  "SHELL",
  "LANG",
  "TERM",
  "TMPDIR",
  "TMP",
  "TEMP",
  "SYSTEMROOT",
  "USERPROFILE",
  "APPDATA",
  "LOCALAPPDATA",
  "HTTP_PROXY",
  "HTTPS_PROXY",
  "NO_PROXY",
  "SSL_CERT_FILE",
]);
const ENV_ALLOWED_PREFIXES = [
  "LC_",
  "XDG_",
  "ANTHROPIC_",
  "OPENAI_",
  "CLAUDE_",
  "ACP_ACPX_",
  "NPM_CONFIG_",
];

/** Child env for acpx: an allowlist, so ACP_WEB_TOKEN and other secrets stay behind. */
export function acpxEnv(
  source: NodeJS.ProcessEnv | Record<string, string | undefined> = process.env,
) {
  const env = {} as NodeJS.ProcessEnv;
  for (const [name, value] of Object.entries(source)) {
    const allowed =
      ENV_ALLOWED_NAMES.has(name) ||
      ENV_ALLOWED_PREFIXES.some((prefix) => name.startsWith(prefix));
    if (allowed && value !== undefined) env[name] = value;
  }
  return env;
}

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
      env: acpxEnv(),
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
    signal?.addEventListener(ABORT_EVENT, onAbort, { once: true });
    const cleanup = () => {
      clearTimeout(timer);
      signal?.removeEventListener(ABORT_EVENT, onAbort);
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
  /** Kills the acpx child when aborted (for example on client disconnect). */
  signal?: AbortSignal;
}): AsyncGenerator<string> {
  const { workspace, sessionName, prompt } = options;
  const system =
    options.systemPrompt !== undefined
      ? options.systemPrompt
      : buildFullSystemPrompt(workspace, options.preflight);
  const fileBody = composeAcpxPromptFileBody(system, prompt);
  const dir = await mkdtemp(join(tmpdir(), "acpx-prompt-"));
  let child: ChildProcess | undefined;
  const onAbort = () => child?.kill(KILL_SIGNAL);
  try {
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

    const proc = spawn(npxBinary(), args, {
      env: acpxEnv(),
      stdio: [IGNORE_STDIO, PIPE_STDIO, PIPE_STDIO],
    });
    child = proc;
    const closed = new Promise<number | null>((resolve) => {
      proc.on(CLOSE_EVENT, (c) => resolve(c));
    });
    if (options.signal?.aborted) onAbort();
    options.signal?.addEventListener(ABORT_EVENT, onAbort, { once: true });

    let stderrTail = "";
    proc.stderr.setEncoding(UTF8_ENCODING);
    proc.stderr.on(DATA_EVENT, (chunk: string) => {
      stderrTail = `${stderrTail}${chunk}`.slice(-ACPX_STDERR_TAIL_CHARS);
    });

    const rl = createInterface({ input: proc.stdout });
    try {
      for await (const line of rl) {
        const rendered = renderAcpxEvent(parseAcpxLine(line));
        if (rendered) yield rendered;
      }
    } finally {
      rl.close();
    }

    const code = await closed;
    if (options.signal?.aborted) throw new Error("acpx run aborted");
    if (code !== 0) {
      const tail = stderrTail.trim();
      throw new Error(tail || `acpx exited with code ${code ?? "unknown"}`);
    }
  } finally {
    options.signal?.removeEventListener(ABORT_EVENT, onAbort);
    if (child && child.exitCode === null && child.signalCode === null) {
      child.kill(KILL_SIGNAL);
    }
    await rm(dir, { recursive: true, force: true });
  }
}
