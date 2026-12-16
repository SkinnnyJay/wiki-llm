import type { UIMessage } from "ai";
import { createUIMessageStream, createUIMessageStreamResponse } from "ai";

import {
  ensureClaudeSession,
  getWorkspaceDir,
  streamAcpxClaudePrompt,
} from "@/lib/acpx";
import { lastUserText } from "@/lib/chat-request";
import { CHAT_BLOCKED } from "@/lib/constants/desk-status";
import { JSON_CONTENT_TYPE } from "@/lib/constants/http";
import { normalizeSessionName } from "@/lib/session-name";
import { getSystemPromptForTurn } from "@/lib/system-prompt";
import { isObjectType, isString } from "@/lib/type-guards";
import { requireWebToken } from "@/lib/web-auth";
import {
  chatGateFor,
  computeWikiPreflight,
  preflightForClient,
} from "@/lib/wiki-preflight";

export const runtime = "nodejs";
export const maxDuration = 300;

const HTTP_BAD_REQUEST = 400;
const HTTP_INTERNAL_ERROR = 500;
const HTTP_SERVICE_UNAVAILABLE = 503;

type ChatRequestBody = {
  messages?: unknown;
  sessionName?: unknown;
};

function jsonResponse(status: number, body: object): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": JSON_CONTENT_TYPE },
  });
}

function badRequest(error: string): Response {
  return jsonResponse(HTTP_BAD_REQUEST, { error });
}

function isChatMessages(value: unknown): value is UIMessage[] {
  return (
    Array.isArray(value) &&
    value.every((message) => {
      if (!message || !isObjectType(message)) return false;
      const candidate = message as { role?: unknown; parts?: unknown };
      return isString(candidate.role) && Array.isArray(candidate.parts);
    })
  );
}

type ChatTurn = {
  messages: UIMessage[];
  sessionName: string;
  prompt: string;
};

async function parseChatTurn(req: Request): Promise<ChatTurn | Response> {
  let body: unknown;
  try {
    body = await req.json();
  } catch {
    return badRequest("Invalid JSON request body");
  }
  if (!body || !isObjectType(body) || Array.isArray(body)) {
    return badRequest("Invalid request body");
  }
  const requestBody = body as ChatRequestBody;
  if (!isChatMessages(requestBody.messages)) {
    return badRequest("Invalid messages array");
  }
  const sessionName = normalizeSessionName(requestBody.sessionName);
  if (!sessionName) {
    return badRequest("Invalid session name");
  }
  const prompt = lastUserText(requestBody.messages);
  if (!prompt) {
    return badRequest("Missing user message");
  }
  return { messages: requestBody.messages, sessionName, prompt };
}

function preflightError(
  preflight: ReturnType<typeof computeWikiPreflight>,
): Response | null {
  if (chatGateFor(preflight) !== CHAT_BLOCKED) return null;
  return jsonResponse(HTTP_SERVICE_UNAVAILABLE, {
    error: "wiki-llm skills not available",
    detail:
      "The server could not find the plugin checkout (skills/wiki-setup/SKILL.md). Set LLM_WIKI_PLUGIN_ROOT to the wiki-llm repo root, or point ACP_WORKSPACE inside that repo. Override: ACP_WEB_SKIP_SKILL_CHECK=1",
    preflight: preflightForClient(preflight),
  });
}

function systemPromptError(): Response | null {
  try {
    getSystemPromptForTurn();
    return null;
  } catch (e) {
    const detail = e instanceof Error ? e.message : String(e);
    return jsonResponse(HTTP_INTERNAL_ERROR, {
      error: "System prompt unavailable",
      detail,
    });
  }
}

export async function POST(req: Request) {
  const authError = requireWebToken(req);
  if (authError) return authError;

  const turn = await parseChatTurn(req);
  if (turn instanceof Response) return turn;
  const { messages, sessionName, prompt } = turn;

  const promptError = systemPromptError();
  if (promptError) return promptError;

  const workspace = getWorkspaceDir();
  const preflight = computeWikiPreflight(workspace);
  const gateError = preflightError(preflight);
  if (gateError) return gateError;

  const stream = createUIMessageStream({
    originalMessages: messages,
    execute: async ({ writer }) => {
      const id = crypto.randomUUID();
      writer.write({ type: "text-start", id });
      try {
        ensureClaudeSession(workspace, sessionName);
        for await (const delta of streamAcpxClaudePrompt({
          workspace,
          sessionName,
          prompt,
          preflight,
        })) {
          if (delta) {
            writer.write({ type: "text-delta", id, delta });
          }
        }
      } catch (e) {
        const msg = e instanceof Error ? e.message : String(e);
        writer.write({
          type: "text-delta",
          id,
          delta: `\n\n[error] ${msg}\n`,
        });
      } finally {
        writer.write({ type: "text-end", id });
      }
    },
  });

  return createUIMessageStreamResponse({ stream });
}
