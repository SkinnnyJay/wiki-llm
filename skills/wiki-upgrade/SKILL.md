---
name: wiki-upgrade
description: Update the llm-wiki plugin repo (git pull), re-run setup, and sanity-check vault config against the new version.
disable-model-invocation: true
---

# Wiki upgrade — Self-update

Update the **wiki-llm** plugin checkout (this repository), re-run **`./setup`** if present, and verify the user’s **`llm-wiki/config.json`** still matches the template schema expectations. **No telemetry**.

## Pre-flight

0. Marketplace install (no git checkout): tell the user to run **`/plugin marketplace update wiki-llm`** and **`/reload-plugins`**, then skip to Step 4.
1. Otherwise confirm the user is at the **plugin repo root** (contains **`bin/llm-wiki`**, **`scripts/llm_wiki.py`**, **`.claude-plugin/plugin.json`**). If they only have a vault, tell them to `git pull` in the plugin clone they use for development.

## Steps

### Step 1 — Fetch and merge

```bash
git status
git pull --ff-only
```

If merge conflicts or non-ff: stop and ask the user to resolve manually.

### Step 2 — Re-run setup script (optional)

If **`./setup`** exists and is executable:

```bash
chmod +x ./setup
./setup
```

It makes **`bin/llm-wiki`** executable, checks the CLI and prints next steps.

### Step 3 — Changelog

Show **recent** changes:

```bash
git log -1 --oneline
# Optional: head CHANGELOG.md
```

### Step 4 — Vault compatibility

- Run **`bin/llm-wiki --vault /path/to/llm-wiki doctor`** (`--vault` goes before the subcommand).
- To add new config keys, run the same command with **`doctor --fix`** after they confirm. Tell them first that it also updates the config `version` and replaces `null` or empty non-secret values with defaults. A `null` `memory.max_sessions` becomes `50`, which prunes older sessions; `0` keeps them all.

## Done looks like

- Plugin repo is **up to date** with `origin` (or user knows why not).
- **`./setup`** ran without fatal errors, or user skipped with reason recorded.
- User knows whether to re-run **`llm-wiki setup`** / **`wiki-setup`** for vault-only changes.

## Artifacts

Reads: git history, **`CHANGELOG.md`**, optional **`llm-wiki/config.json`**. Writes: none except user-edited files from setup.

## Related skills

- **wiki-setup** — vault reconfiguration after breaking template changes  
- **wiki-status** — verify tools after upgrade  

## Smoke check

- **CLI:** From the plugin repo root: `llm-wiki check` and `python3 -m compileall scripts` (optional syntax check).
- **Prompt:** Invoke this skill; confirm upgrade checks git remote and plugin root paths.
