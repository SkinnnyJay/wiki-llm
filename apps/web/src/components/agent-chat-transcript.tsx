import type { UIMessage } from "ai";
import { Bot } from "lucide-react";

import {
  Conversation,
  ConversationContent,
  ConversationEmptyState,
  ConversationScrollButton,
} from "@/components/ai-elements/conversation";
import {
  Message,
  MessageContent,
  MessageResponse,
} from "@/components/ai-elements/message";
import { getTextFromUIMessage } from "@/lib/chat-request";

function TranscriptMessage({ message: m }: { message: UIMessage }) {
  const text = getTextFromUIMessage(m);
  if (m.role === "system") {
    return (
      <Message from="assistant">
        <MessageContent className="border border-dashed bg-muted/50 px-3 py-2 text-xs text-muted-foreground">
          {text}
        </MessageContent>
      </Message>
    );
  }
  return (
    <Message from={m.role}>
      <MessageContent>
        {m.role === "assistant" ? (
          <MessageResponse>{text}</MessageResponse>
        ) : (
          <span className="whitespace-pre-wrap">{text}</span>
        )}
      </MessageContent>
    </Message>
  );
}

export function AgentChatTranscript({
  messages,
  error,
}: {
  messages: UIMessage[];
  error: Error | undefined;
}) {
  return (
    <Conversation className="min-h-0 flex-1">
      <ConversationContent className="mx-auto w-full max-w-3xl gap-5 px-4 py-6">
        {messages.length === 0 ? (
          <ConversationEmptyState
            className="py-6"
            description="Use the same workflows as the plugin: wiki-status, wiki-pipeline, wiki-research, wiki-fetch, wiki-ingest, wiki-lint, wiki-learn, and more. Each turn includes your vault path and installed skill names. Claude runs through acpx on this machine."
            icon={<Bot className="size-10 opacity-70" />}
            title="Build and research your wiki"
          />
        ) : (
          messages.map((m: UIMessage) => (
            <TranscriptMessage key={m.id} message={m} />
          ))
        )}
        {error ? (
          <div className="rounded-lg border border-destructive/40 bg-destructive/5 px-4 py-3 text-sm text-destructive">
            {error.message}
          </div>
        ) : null}
      </ConversationContent>
      <ConversationScrollButton />
    </Conversation>
  );
}
