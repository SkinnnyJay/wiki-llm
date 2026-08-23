export const VAULT_SETUP_STATES = [
  "missing",
  "no_config",
  "incomplete",
  "ready",
] as const;

export type VaultSetupState = (typeof VAULT_SETUP_STATES)[number];
export const DEFAULT_VAULT_SETUP: VaultSetupState = "missing";

/** The vault directory is on disk for every state except `missing`. */
export function vaultExistsFor(setup: VaultSetupState): boolean {
  return setup !== "missing";
}

export const ACPX_PERMISSION_MODES = [
  "approve-reads",
  "approve-all",
  "deny-all",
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
  "allowed_skipped_check",
  "blocked",
] as const;

/** Whether POST /api/chat will run, and why. */
export type ChatGate = (typeof CHAT_GATES)[number];
export const DEFAULT_CHAT_GATE: ChatGate = "blocked";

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
