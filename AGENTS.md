# AGENTS — wiki-llm

The block below is generated; see the first pitfall before editing it.

<!-- BEGIN AGENTS_SHARED -->
## What this repo is

The **llm-wiki** plugin: a Python CLI (`bin/llm-wiki`, code in `scripts/`), slash-command prompts (`commands/`), skills (`skills/*/SKILL.md`), agents (`agents/`) and a persona (`prompts/PERSONA.md`). The vaults it manages hold `raw/` (sources), `wiki/` (curated pages) and `outputs/` (drafts); see `docs/ETHOS.md` and `docs/WORKFLOWS.md`. Cursor reads these rules from `rules/llm-wiki.mdc`; other agents without the plugin can use `commands/*.md` as prompts.

## Checks

CI runs these from the repo root (tools: `pip install -r requirements-dev.txt` in a venv):

```bash
python3 scripts/llm_wiki.py check --plugin-repo
ruff check scripts tests benchmarks
ruff format --check scripts tests benchmarks
python3 scripts/checks/source_limits.py
basedpyright scripts benchmarks
python3 -m pytest tests/              # one file: python3 -m pytest tests/test_dedup.py
```

`apps/web` has its own checks: `npx tsc --noEmit`, `npm run lint`, `npm run lint:strings`, `npm run test:unit`, `npm run build`, `npm run test:http`. Network, paid-CLI and browser tests are off by default (`docs/ENV.md`).

## Pitfalls

- `AGENTS.md`, `CLAUDE.md` and `rules/llm-wiki.mdc` share this block. Edit `docs/AGENTS.shared.md`, then run `bin/llm-wiki sync-agent-docs`; `check --plugin-repo` fails on drift.
- Do not create a `.claude/` directory in the plugin root, even for gitignored settings: Claude Code then stops loading `skills/` ([anthropics/claude-code#44120](https://github.com/anthropics/claude-code/issues/44120)).
- Do not set `PYTHONPATH=scripts` (relative): it can crash Python 3.14+ at startup. The CLI adds `scripts/` to `sys.path` itself.
- The MCP server is stdlib-only on purpose; do not add a required pip dependency. Optional ones go in `requirements-optional.txt`.
- Personal or demo scripts go in `scripts/.tmp/` (gitignored).
- Tests check the docs: every skill and command needs a `## Smoke check` section with a CLI and a Prompt line; a new `wiki-*` skill goes in `SKILL_EVALS` or `SKILL_EVAL_EXCLUDE` (`tests/skill_eval_cases.py`); a new command is listed in `docs/index.html` and `docs/SLASH-COMMANDS.md`. New skills start from `skills/SKILL-TEMPLATE.md`.
- Keep `templates/llm-wiki/` (`CLAUDE.md`, config schema) consistent with `examples/minimal-vault/`, `README.md` and `docs/WORKFLOWS.md`.

## Reference

`docs/CONFIGURATION.md` (config keys), `skills/references/mcp-and-kg.md` (MCP server, search backends, knowledge graph), `skills/references/pipeline-artifacts.md` (what each vault stage reads and writes), `benchmarks/README.md`.
<!-- END AGENTS_SHARED -->
