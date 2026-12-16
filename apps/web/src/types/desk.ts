import {
  APPROVE_ALL_MODE,
  DENY_ALL_MODE,
} from "@/lib/constants/agent-protocol";
import {
  CHAT_ALLOWED_SKIPPED_CHECK,
  CHAT_BLOCKED,
  STATUS_READY,
  VAULT_INCOMPLETE,
  VAULT_MISSING,
  VAULT_NO_CONFIG,
} from "@/lib/constants/desk-status";
export const VAULT_SETUP_STATES = [
  VAULT_MISSING,
  VAULT_NO_CONFIG,
  VAULT_INCOMPLETE,
  STATUS_READY,
] as const;

export type VaultSetupState = (typeof VAULT_SETUP_STATES)[number];
export const DEFAULT_VAULT_SETUP: VaultSetupState = VAULT_MISSING;

/** The vault directory is on disk for every state except `missing`. */
export function vaultExistsFor(setup: VaultSetupState): boolean {
  return setup !== VAULT_MISSING;
}

export const ACPX_PERMISSION_MODES = [
  "approve-reads",
  APPROVE_ALL_MODE,
  DENY_ALL_MODE,
] as const;

export type AcpxPermissionMode = (typeof ACPX_PERMISSION_MODES)[number];
export const DEFAULT_ACPX_PERMISSION_MODE: AcpxPermissionMode = "approve-reads";

/**
 * Plugin skills discovery. `ready` is the only state that carries a usable
 * plugin root and skill list, so readers cannot assert one without the other.
 */
export type SkillsState =
  | { status: "ready"; pluginRoot: string; names: string[] }
  | { status: "unavailable"; pluginRoot: string | null };

export const CHAT_GATES = [
  "allowed",
  CHAT_ALLOWED_SKIPPED_CHECK,
  CHAT_BLOCKED,
] as const;

/** Whether POST /api/chat will run, and why. */
export type ChatGate = (typeof CHAT_GATES)[number];
export const DEFAULT_CHAT_GATE: ChatGate = CHAT_BLOCKED;

export type PreflightClient = {
  skills: SkillsState;
  skillsResolvedFrom: "env" | "walk" | null;
  vaultSetup: VaultSetupState;
  llmWikiBinExists: boolean;
  chatGate: ChatGate;
  issues: string[];
};

export type DeskConfig = {
  workspacePath: string;
  displayName: string;
  vaultPath: string;
  vaultSetup: VaultSetupState;
  acpxPermissionMode: AcpxPermissionMode;
  preflight: PreflightClient;
};

/** What the desk UI knows about `/api/config` right now. */
export type DeskState =
  | { status: "loading" }
  | { status: "ready"; desk: DeskConfig }
  | { status: "error"; message: string };
