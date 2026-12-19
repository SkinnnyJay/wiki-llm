"use client";

import * as React from "react";

import { AgentChatPanel } from "@/components/agent-chat-panel";
import { WorkspaceExplorer } from "@/components/workspace-explorer";
import {
  STATUS_ERROR,
  STATUS_LOADING,
  STATUS_READY,
} from "@/lib/constants/desk-status";
import {
  CONFIG_API_PATH,
  DESK_NONCE_HEADER,
  SAME_ORIGIN,
  SESSION_API_PATH,
} from "@/lib/constants/http";
import { decodeDeskConfig } from "@/lib/desk-config";
import {
  DEFAULT_SESSION_NAME,
  GENERATED_SESSION_ID_LENGTH,
  RECENT_SESSION_LIMIT,
} from "@/lib/session-name";
import type { DeskState } from "@/types/desk";

const HEX_RADIX = 16;

function randomSessionName() {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return `thread-${crypto.randomUUID().slice(0, GENERATED_SESSION_ID_LENGTH)}`;
  }
  return `thread-${Math.random()
    .toString(HEX_RADIX)
    .slice(2, 2 + GENERATED_SESSION_ID_LENGTH)}`;
}

async function fetchDeskConfig(nonce: string) {
  const session = await fetch(SESSION_API_PATH, {
    method: "POST",
    credentials: SAME_ORIGIN,
    headers: { [DESK_NONCE_HEADER]: nonce },
  });
  if (!session.ok) {
    throw new Error(`/api/session responded ${session.status}`);
  }
  const res = await fetch(CONFIG_API_PATH, {
    method: "GET",
    credentials: SAME_ORIGIN,
  });
  if (!res.ok) {
    throw new Error(`/api/config responded ${res.status}`);
  }
  const data: unknown = await res.json();
  const desk = decodeDeskConfig(data);
  if (!desk) {
    throw new Error("Invalid Agent Desk configuration response");
  }
  return desk;
}

function useDeskState(nonce: string): DeskState {
  const [deskState, setDeskState] = React.useState<DeskState>({
    status: STATUS_LOADING,
  });

  React.useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const desk = await fetchDeskConfig(nonce);
        if (cancelled) return;
        setDeskState({ status: STATUS_READY, desk });
      } catch (e) {
        if (cancelled) return;
        setDeskState({
          status: STATUS_ERROR,
          message: e instanceof Error ? e.message : String(e),
        });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [nonce]);

  return deskState;
}

export function ChatApp({ nonce }: { nonce: string }) {
  const deskState = useDeskState(nonce);
  const [sessionName, setSessionName] = React.useState(DEFAULT_SESSION_NAME);
  const [recentSessions, setRecentSessions] = React.useState<string[]>([
    DEFAULT_SESSION_NAME,
  ]);

  const chatId = `acpx:${sessionName}`;

  const bumpRecent = React.useCallback((name: string) => {
    setRecentSessions((prev) => {
      const next = [name, ...prev.filter((s) => s !== name)];
      return next.slice(0, RECENT_SESSION_LIMIT);
    });
  }, []);

  const onSessionNameChange = React.useCallback(
    (name: string) => {
      setSessionName(name);
      bumpRecent(name);
    },
    [bumpRecent],
  );

  const onNewChat = React.useCallback(() => {
    const name = randomSessionName();
    setSessionName(name);
    bumpRecent(name);
  }, [bumpRecent]);

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-0 overflow-y-auto lg:flex-row lg:gap-4 lg:overflow-hidden lg:p-4">
      <WorkspaceExplorer
        deskState={deskState}
        sessionName={sessionName}
        recentSessions={recentSessions}
        onSessionNameChange={onSessionNameChange}
        onNewChat={onNewChat}
      />
      <AgentChatPanel
        deskState={deskState}
        sessionName={sessionName}
        chatId={chatId}
      />
    </div>
  );
}
