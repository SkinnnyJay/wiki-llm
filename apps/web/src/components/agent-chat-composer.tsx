import type { ChatStatus } from "ai";

import type { PromptInputMessage } from "@/components/ai-elements/prompt-input";
import {
  PromptInput,
  PromptInputFooter,
  PromptInputSubmit,
  PromptInputTextarea,
  PromptInputTools,
} from "@/components/ai-elements/prompt-input";
import { Suggestion } from "@/components/ai-elements/suggestion";
import { OUTLINE_VARIANT } from "@/lib/constants/ui";
import { cn } from "@/lib/utils";

const STARTERS = [
  "Using wiki-status, what should I check before research?",
  "Walk wiki-pipeline for my vault from raw/ through validate.",
  "How do wiki-learn and .agent-memory.md fit into daily use?",
  "How do I run `llm-wiki validate` on this vault?",
];

export function AgentChatComposer({
  canSend,
  placeholder,
  status,
  onStarter,
  onSubmit,
  onStop,
}: {
  canSend: boolean;
  placeholder: string;
  status: ChatStatus;
  onStarter: (starter: string) => void;
  onSubmit: (message: PromptInputMessage) => Promise<void>;
  onStop: () => void;
}) {
  return (
    <div className="shrink-0 border-t border-border/60 bg-card/90 px-4 py-4 backdrop-blur supports-[backdrop-filter]:bg-card/75">
      <div className="mx-auto w-full max-w-3xl space-y-3">
        <div className="flex flex-wrap gap-2">
          {STARTERS.map((label) => (
            <Suggestion
              key={label}
              suggestion={label}
              onClick={() => onStarter(label)}
              variant={OUTLINE_VARIANT}
              disabled={!canSend}
              className="max-w-full whitespace-normal text-left text-xs leading-snug disabled:pointer-events-none disabled:opacity-40"
            />
          ))}
        </div>

        <PromptInput
          className={cn(
            "rounded-2xl border border-border/80 bg-background shadow-sm",
            !canSend && "pointer-events-none opacity-60",
          )}
          onSubmit={onSubmit}
        >
          <PromptInputTextarea disabled={!canSend} placeholder={placeholder} />
          <PromptInputFooter>
            <PromptInputTools>
              <span className="text-muted-foreground text-xs">
                Enter send · Shift+Enter newline
              </span>
            </PromptInputTools>
            <PromptInputSubmit onStop={onStop} status={status} />
          </PromptInputFooter>
        </PromptInput>
      </div>
    </div>
  );
}
