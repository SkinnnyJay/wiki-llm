import { STATUS_READY, STATUS_UNAVAILABLE } from "@/lib/constants/desk-status";
import { isObjectType, isString } from "@/lib/type-guards";
import type { DeskConfig, PreflightClient, SkillsState } from "@/types/desk";
import {
  ACPX_PERMISSION_MODES,
  CHAT_GATES,
  DEFAULT_ACPX_PERMISSION_MODE,
  DEFAULT_CHAT_GATE,
  DEFAULT_VAULT_SETUP,
  VAULT_SETUP_STATES,
} from "@/types/desk";

export const DEFAULT_PREFLIGHT: PreflightClient = {
  skills: { status: STATUS_UNAVAILABLE, pluginRoot: null },
  skillsResolvedFrom: null,
  vaultSetup: DEFAULT_VAULT_SETUP,
  llmWikiBinExists: false,
  chatGate: DEFAULT_CHAT_GATE,
  issues: [],
};

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || !isObjectType(value) || Array.isArray(value)) return null;
  return value as Record<string, unknown>;
}

function optionalString(
  record: Record<string, unknown>,
  key: string,
  fallback: string,
): string | null {
  const value = record[key];
  return value === undefined ? fallback : isString(value) ? value : null;
}

function optionalBoolean(
  record: Record<string, unknown>,
  key: string,
  fallback: boolean,
): boolean | null {
  const value = record[key];
  return value === undefined
    ? fallback
    : typeof value === "boolean"
      ? value
      : null;
}

function optionalStringArray(
  record: Record<string, unknown>,
  key: string,
  fallback: string[],
): string[] | null {
  const value = record[key];
  if (value === undefined) return fallback;
  return Array.isArray(value) && value.every((item) => isString(item))
    ? value
    : null;
}

function optionalUnion<T extends readonly string[]>(
  record: Record<string, unknown>,
  key: string,
  allowed: T,
  fallback: T[number],
): T[number] | null {
  const value = record[key];
  if (value === undefined) return fallback;
  return isString(value) && allowed.includes(value) ? value : null;
}

/** A skills payload is only decodable as one of the two states, never a mix. */
function decodeSkills(value: unknown): SkillsState | null {
  if (value === undefined) return DEFAULT_PREFLIGHT.skills;
  const record = asRecord(value);
  if (!record) return null;
  const pluginRoot = record.pluginRoot;

  if (record.status === STATUS_READY) {
    if (!isString(pluginRoot)) return null;
    const names = optionalStringArray(record, "names", []);
    if (!names) return null;
    return { status: STATUS_READY, pluginRoot, names };
  }
  if (record.status === STATUS_UNAVAILABLE) {
    if (pluginRoot === undefined || pluginRoot === null) {
      return { status: STATUS_UNAVAILABLE, pluginRoot: null };
    }
    if (isString(pluginRoot)) {
      return { status: STATUS_UNAVAILABLE, pluginRoot };
    }
  }
  return null;
}

function decodePreflight(value: unknown): PreflightClient | null {
  if (value === undefined) return DEFAULT_PREFLIGHT;
  const record = asRecord(value);
  if (!record) return null;

  const skillsResolvedFrom = record.skillsResolvedFrom;
  const skills = decodeSkills(record.skills);
  const vaultSetup = optionalUnion(
    record,
    "vaultSetup",
    VAULT_SETUP_STATES,
    DEFAULT_VAULT_SETUP,
  );
  const chatGate = optionalUnion(
    record,
    "chatGate",
    CHAT_GATES,
    DEFAULT_CHAT_GATE,
  );
  const issues = optionalStringArray(record, "issues", []);
  const llmWikiBinExists = optionalBoolean(record, "llmWikiBinExists", false);

  if (
    (skillsResolvedFrom !== undefined &&
      skillsResolvedFrom !== null &&
      skillsResolvedFrom !== "env" &&
      skillsResolvedFrom !== "walk") ||
    !skills ||
    !vaultSetup ||
    !chatGate ||
    !issues ||
    llmWikiBinExists === null
  ) {
    return null;
  }

  return {
    skills,
    skillsResolvedFrom: skillsResolvedFrom ?? null,
    vaultSetup,
    llmWikiBinExists,
    chatGate,
    issues,
  };
}

/** Decode the localhost `/api/config` response before it reaches UI state. */
export function decodeDeskConfig(value: unknown): DeskConfig | null {
  const record = asRecord(value);
  if (!record || !isString(record.workspacePath)) return null;

  const displayName = optionalString(record, "displayName", "(unknown)");
  const vaultPath = optionalString(record, "vaultPath", "");
  const vaultSetup = optionalUnion(
    record,
    "vaultSetup",
    VAULT_SETUP_STATES,
    DEFAULT_VAULT_SETUP,
  );
  const acpxPermissionMode = optionalUnion(
    record,
    "acpxPermissionMode",
    ACPX_PERMISSION_MODES,
    DEFAULT_ACPX_PERMISSION_MODE,
  );
  const preflight = decodePreflight(record.preflight);

  if (
    displayName === null ||
    vaultPath === null ||
    !vaultSetup ||
    !acpxPermissionMode ||
    !preflight
  ) {
    return null;
  }

  return {
    workspacePath: record.workspacePath,
    displayName,
    vaultPath,
    vaultSetup,
    acpxPermissionMode,
    preflight,
  };
}
