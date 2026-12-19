"use client";

import { AlertTriangle } from "lucide-react";
import type * as React from "react";

import { Badge } from "@/components/ui/badge";
import {
  CHAT_ALLOWED_SKIPPED_CHECK,
  CHAT_BLOCKED,
  STATUS_ERROR,
  STATUS_LOADING,
  STATUS_READY,
} from "@/lib/constants/desk-status";
import {
  MEDIUM_WEIGHT_CLASS,
  MONOSPACE_CLASS,
  MUTED_VARIANT,
  OUTLINE_VARIANT,
} from "@/lib/constants/ui";
import { vaultSetupLabel } from "@/lib/desk-copy";
import type { AcpxPermissionMode, DeskConfig, DeskState } from "@/types/desk";
import { vaultExistsFor } from "@/types/desk";

const ASK_PLACEHOLDER = "Ask using wiki-llm skills (vault, research, ingest…)…";

export type PanelView = {
  canSend: boolean;
  /** Bar rendered above the header (loading, error, or a chat-gate banner). */
  notice: React.ReactNode;
  vaultBadge: React.ReactNode;
  gateLabel: string;
  gateTitle: string | null;
  permissionMode: AcpxPermissionMode | null;
  placeholder: string;
};

function NoticeBar({
  tone,
  children,
}: {
  tone: "warning" | "muted";
  children: React.ReactNode;
}) {
  if (tone === MUTED_VARIANT) {
    return (
      <div className="shrink-0 border-b border-border/60 bg-muted/50 px-4 py-2 text-xs text-muted-foreground">
        {children}
      </div>
    );
  }
  return (
    <div className="flex shrink-0 items-start gap-2 border-b border-amber-500/40 bg-amber-500/10 px-4 py-2.5 text-sm text-amber-950 dark:text-amber-100">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div>{children}</div>
    </div>
  );
}

function readyView(desk: DeskConfig): PanelView {
  const gate = desk.preflight.chatGate;
  const vaultExists = vaultExistsFor(desk.vaultSetup);

  const notice =
    gate === CHAT_BLOCKED ? (
      <NoticeBar tone="warning">
        <p className={MEDIUM_WEIGHT_CLASS}>
          Plugin skills required before Claude runs
        </p>
        <p className="text-xs opacity-90">
          Set <span className={MONOSPACE_CLASS}>LLM_WIKI_PLUGIN_ROOT</span> to
          the wiki-llm repo root, or set{" "}
          <span className={MONOSPACE_CLASS}>ACP_WORKSPACE</span> inside that
          checkout. Emergency override:{" "}
          <span className={MONOSPACE_CLASS}>ACP_WEB_SKIP_SKILL_CHECK=1</span>.
        </p>
      </NoticeBar>
    ) : gate === CHAT_ALLOWED_SKIPPED_CHECK ? (
      <NoticeBar tone={MUTED_VARIANT}>
        <span className={MONOSPACE_CLASS}>ACP_WEB_SKIP_SKILL_CHECK=1</span> —
        server will start Claude without verifying local{" "}
        <span className={MONOSPACE_CLASS}>skills/</span>; prompts will lack the
        installed skill list.
      </NoticeBar>
    ) : null;

  const vaultBadge = !vaultExists ? (
    <div className="mt-2">
      <Badge
        variant={OUTLINE_VARIANT}
        className="border-amber-500/50 text-amber-800 dark:text-amber-200"
      >
        Vault folder not found — run{" "}
        <span className={MONOSPACE_CLASS}>llm-wiki setup</span> or set{" "}
        <span className={MONOSPACE_CLASS}>LLM_WIKI_VAULT</span>
      </Badge>
    </div>
  ) : desk.vaultSetup !== STATUS_READY ? (
    <div className="mt-2">
      <Badge variant={OUTLINE_VARIANT} className="text-xs font-normal">
        {vaultSetupLabel(desk.vaultSetup)} — finish wiki-setup when ready
      </Badge>
    </div>
  ) : null;

  return {
    canSend: gate !== CHAT_BLOCKED,
    notice,
    vaultBadge,
    gateLabel: gate === CHAT_BLOCKED ? "Blocked" : "Ready",
    gateTitle:
      gate === CHAT_ALLOWED_SKIPPED_CHECK ? "ACP_WEB_SKIP_SKILL_CHECK=1" : null,
    permissionMode: desk.acpxPermissionMode,
    placeholder:
      gate === CHAT_BLOCKED
        ? "Resolve plugin skills first (see banner)…"
        : ASK_PLACEHOLDER,
  };
}

/**
 * Single switch over the desk state. `canSend` is deliberately false for every
 * non-ready status: until `/api/config` is decoded the server gate is unknown,
 * so the composer stays closed without claiming the install is broken.
 */
export function panelView(state: DeskState): PanelView {
  switch (state.status) {
    case STATUS_LOADING:
      return {
        canSend: false,
        notice: (
          <NoticeBar tone={MUTED_VARIANT}>
            Loading desk configuration…
          </NoticeBar>
        ),
        vaultBadge: null,
        gateLabel: "Loading…",
        gateTitle: null,
        permissionMode: null,
        placeholder: "Loading desk configuration…",
      };
    case STATUS_ERROR:
      return {
        canSend: false,
        notice: (
          <NoticeBar tone="warning">
            <p className={MEDIUM_WEIGHT_CLASS}>
              Agent Desk configuration unavailable
            </p>
            <p className="break-words text-xs opacity-90">{state.message}</p>
          </NoticeBar>
        ),
        vaultBadge: null,
        gateLabel: "Unavailable",
        gateTitle: state.message,
        permissionMode: null,
        placeholder: "Desk configuration unavailable — reload after fixing…",
      };
    case STATUS_READY:
      return readyView(state.desk);
  }
}
