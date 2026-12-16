import { Sparkles } from "lucide-react";

import type { PanelView } from "@/components/agent-chat-view";
import { Badge } from "@/components/ui/badge";
import {
  DEFAULT_VARIANT,
  MUTED_SMALL_TEXT_CLASS,
  OUTLINE_VARIANT,
} from "@/lib/constants/ui";

export function AgentChatHeader({
  view,
  busy,
  sessionName,
}: {
  view: PanelView;
  busy: boolean;
  sessionName: string;
}) {
  return (
    <header className="shrink-0 border-b border-border/60 bg-card/50 px-4 py-3">
      <div className="mx-auto flex max-w-3xl flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10">
              <Sparkles className="h-5 w-5 text-primary" />
            </div>
            <div>
              <h1 className="text-base font-semibold tracking-tight">
                wiki-llm agent
              </h1>
              <p className={MUTED_SMALL_TEXT_CLASS}>
                Research · ingest · build · learn — same skills as the CLI
              </p>
            </div>
          </div>
          {view.vaultBadge}
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <Badge
            variant={busy ? DEFAULT_VARIANT : "secondary"}
            title={view.gateTitle ?? undefined}
          >
            {busy ? "Running" : view.gateLabel}
          </Badge>
          {view.permissionMode ? (
            <Badge
              variant={OUTLINE_VARIANT}
              className="font-mono text-xs font-normal"
            >
              {view.permissionMode}
            </Badge>
          ) : null}
          <Badge
            variant={OUTLINE_VARIANT}
            className="hidden max-w-[12rem] truncate font-mono text-xs font-normal sm:inline-flex"
            title={sessionName}
          >
            {sessionName}
          </Badge>
        </div>
      </div>
    </header>
  );
}
