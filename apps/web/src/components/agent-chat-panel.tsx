"use client";

import { useChat } from "@ai-sdk/react";
import { DefaultChatTransport } from "ai";
import * as React from "react";

import { AgentChatComposer } from "@/components/agent-chat-composer";
import { AgentChatHeader } from "@/components/agent-chat-header";
import { AgentChatTranscript } from "@/components/agent-chat-transcript";
import { panelView } from "@/components/agent-chat-view";
import type { PromptInputMessage } from "@/components/ai-elements/prompt-input";
import {
  STREAMING_STATUS,
  SUBMITTED_STATUS,
} from "@/lib/constants/agent-protocol";
import { CHAT_API_PATH } from "@/lib/constants/http";
import { cn } from "@/lib/utils";
import { webAuthHeaders } from "@/lib/web-token-client";
import type { DeskState } from "@/types/desk";

function useDeskChat(chatId: string, sessionName: string) {
  const transport = React.useMemo(
    () =>
      new DefaultChatTransport({
        api: CHAT_API_PATH,
        headers: webAuthHeaders(),
        prepareSendMessagesRequest: ({ id, messages, body }) => ({
          body: {
            ...(body ?? {}),
            id,
            messages,
            sessionName,
          },
        }),
      }),
    [sessionName],
  );

  return useChat({
    id: chatId,
    transport,
  });
}

export function AgentChatPanel({
  deskState,
  sessionName,
  chatId,
  className,
}: {
  deskState: DeskState;
  sessionName: string;
  chatId: string;
  className?: string;
}) {
  const view = panelView(deskState);
  const canSend = view.canSend;

  const { messages, sendMessage, status, stop, error } = useDeskChat(
    chatId,
    sessionName,
  );

  const busy = status === STREAMING_STATUS || status === SUBMITTED_STATUS;

  const handlePromptSubmit = React.useCallback(
    async (message: PromptInputMessage) => {
      if (!canSend) return;
      const text = message.text.trim();
      if (!text && !message.files?.length) return;
      if (message.files?.length) {
        await sendMessage({ text: text || "See attached files." });
        return;
      }
      await sendMessage({ text });
    },
    [sendMessage, canSend],
  );

  const sendStarter = React.useCallback(
    (s: string) => {
      if (!canSend) return;
      void sendMessage({ text: s });
    },
    [sendMessage, canSend],
  );

  return (
    <section
      className={cn(
        "flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-none border-0 bg-card/90 shadow-none backdrop-blur-sm lg:rounded-2xl lg:border lg:border-border/80 lg:shadow-sm",
        className,
      )}
    >
      {view.notice}

      <AgentChatHeader view={view} busy={busy} sessionName={sessionName} />

      <div className="relative flex min-h-0 flex-1 flex-col bg-muted/20">
        <AgentChatTranscript messages={messages} error={error} />
        <AgentChatComposer
          canSend={canSend}
          placeholder={view.placeholder}
          status={status}
          onStarter={sendStarter}
          onSubmit={handlePromptSubmit}
          onStop={() => void stop()}
        />
      </div>
    </section>
  );
}
