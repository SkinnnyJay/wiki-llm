import {
  STATUS_READY,
  VAULT_INCOMPLETE,
  VAULT_MISSING,
  VAULT_NO_CONFIG,
} from "@/lib/constants/desk-status";
import type { DeskConfig, VaultSetupState } from "@/types/desk";

const VAULT_SETUP_LABELS: Record<VaultSetupState, string> = {
  [VAULT_MISSING]: "Vault folder not found",
  [VAULT_NO_CONFIG]: "Vault found, not configured yet",
  [VAULT_INCOMPLETE]: "Setup unfinished",
  [STATUS_READY]: "Ready",
};

const SKILLS_SOURCE_LABELS = {
  env: "found through LLM_WIKI_PLUGIN_ROOT",
  walk: "found in the workspace checkout",
} as const;

export function vaultSetupLabel(setup: VaultSetupState): string {
  return VAULT_SETUP_LABELS[setup];
}

export function skillsSourceLabel(
  source: DeskConfig["preflight"]["skillsResolvedFrom"],
): string | null {
  return source ? SKILLS_SOURCE_LABELS[source] : null;
}

export function skillCountLabel(count: number): string {
  return count === 1 ? "1 skill loaded" : `${count} skills loaded`;
}
