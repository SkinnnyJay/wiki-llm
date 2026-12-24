# Contributing to llm-wiki

Track bugs and follow-ups in GitHub issues. Keep a pull request to one change: a feature with its tests, or a docs fix. Split optional adapters or extract skills from core changes. Commit every file the change needs; the registry and contract tests only see committed files.

## Set up

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
```

Use `bin/llm-wiki` or `python3 scripts/llm_wiki.py` to run the CLI. Both set up `sys.path`; do not rely on a relative `PYTHONPATH`. The CLI code layout is described in [WORKFLOWS.md](docs/WORKFLOWS.md#plugin-development--testing).

## Checks

GitHub Actions is off on this repository for now, so run these checks locally from the repository root. [`ci.yml`](.github/workflows/ci.yml) holds the same steps for Python 3.12 and 3.14:

```bash
python3 scripts/llm_wiki.py check --plugin-repo   # agent docs in sync, scripts/ compiles
ruff check scripts tests benchmarks
ruff format --check scripts tests benchmarks
python3 scripts/checks/source_limits.py
basedpyright scripts benchmarks
PYTHONPATH="$PWD/scripts" python3 -m pytest tests/
```

Ruff caps function complexity at 15 and limits branches, returns, arguments, statements and magic values. `source_limits.py` covers `scripts/` and `benchmarks/`: files of at most 300 lines, functions of at most 60, and no string literal of four or more characters repeated three times or more. Fix a violation by splitting the code or naming the value in the module that owns it (`scripts/lib/` for names shared across packages), not with `noqa` or an exclusion.

`./bin/llm-wiki smoke-test` runs the pytest suite and sets the path for you. `--only-contracts` runs the contract tests only, and `--replay` runs the golden replay tests only.

The workflow also compiles a temporary vault, runs a 10-question retrieval benchmark against a stored baseline, smoke-tests a wheel install and a Windows install, and checks `apps/web`. For `apps/web` changes:

```bash
cd apps/web
npm ci
npx tsc --noEmit && npm run lint && npm run lint:strings && npm run test:unit && npm run build && npm run test:http
```

The retrieval job exits green when the dataset download fails and says so in the job summary. That run proves nothing about retrieval.

## Commit messages

Commits follow [Conventional Commits](https://www.conventionalcommits.org/): `type(scope): imperative summary`, under 72 characters, for example `fix(ingest): reject redirects to private addresses`. Use `feat`, `fix`, `docs`, `refactor`, `test`, `perf`, `build`, `ci` or `chore`. Mark a breaking change with `!` after the type or scope. Dependabot uses the `chore(deps)` prefix.

## Opt-in test tiers

Tiers that need the network, a paid CLI or a browser are off by default: `smoke-test --network`, `--claude`, `--codex`, `--browser` and `--rerank-smoke`. A tier that is on but missing its tool fails. Variables and requirements are in [docs/ENV.md](docs/ENV.md#pytest-and-smoke-test).

Claude skill evals strip `ANTHROPIC_*` from the subprocess environment and use project settings only. See [docs/ENV.md](docs/ENV.md) to change that.

## Golden replay fixtures

Fixtures in `tests/fixtures/golden/*.json` list CLI argument sequences (`steps`, with optional `file_checks` and `purge_vault_after`). To record a new one (needs `claude` on `PATH`):

```bash
python3 scripts/qa_record.py --scenario <name>
python3 scripts/qa_extract_fixture.py tests/fixtures/recordings/<file>.jsonl -o tests/fixtures/golden/<name>.json
```

Review the JSON before you commit it. Recordings are gitignored.

## Adding things

| Adding | Also do |
|--------|---------|
| Slash command (`commands/<name>.md`) | `description` frontmatter; a `## Smoke check` section with a CLI line and a Prompt line; link it from [docs/SLASH-COMMANDS.md](docs/SLASH-COMMANDS.md) and `docs/index.html` |
| Skill (`skills/<name>/SKILL.md`) | Start from [skills/SKILL-TEMPLATE.md](skills/SKILL-TEMPLATE.md); for a `wiki-*` skill, add it to `SKILL_EVALS` or `SKILL_EVAL_EXCLUDE` in [`tests/skill_eval_cases.py`](tests/skill_eval_cases.py) |
| CLI subcommand | Define it in `scripts/cli/parsers/` and register it in `scripts/cli/parser.py`; list it in `docs/index.html` and [docs/CLI.md](docs/CLI.md) |
| Ingest adapter | Follow [scripts/ingest/README.md](scripts/ingest/README.md); document it in [docs/ADAPTERS.md](docs/ADAPTERS.md) |
| Environment variable | Document it in [docs/ENV.md](docs/ENV.md) |

Tests enforce most of these rows.

## Agent instructions

`AGENTS.md`, `CLAUDE.md` and `rules/llm-wiki.mdc` share one block. Edit [`docs/AGENTS.shared.md`](docs/AGENTS.shared.md), run `bin/llm-wiki sync-agent-docs`, and commit the result.

## Releasing (maintainers)

1. Describe the changes under `Unreleased` in [CHANGELOG.md](CHANGELOG.md).
2. Run `node scripts/release.mjs <patch|minor|major>`. It sets the version in `scripts/lib/version.py`, `pyproject.toml`, `.claude-plugin/plugin.json` and `.cursor-plugin/plugin.json`, moves the `Unreleased` entries under the new version, and opens a `release/vX.Y.Z` pull request. A test checks that the version files match.
3. Run the checks above, then squash-merge the pull request.
4. Run `node scripts/release.mjs --publish` to tag the merged commit and create the GitHub release. Add `--dry-run` to either step to print what it would do.
5. On a clean machine, install from the marketplace ([docs/INSTALL.md](docs/INSTALL.md)), run `/reload-plugins` and one `/llm-wiki:` command.

The website is GitHub Pages from `/docs` on `main`; see [docs/README.md](docs/README.md).

## Telemetry

The plugin has no built-in analytics. Marketplace hosts may collect install statistics under their own terms.
