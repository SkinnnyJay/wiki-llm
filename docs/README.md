# GitHub Pages (`docs/`)

This folder holds the project documentation and the website. GitHub Pages serves it from the `/docs` directory, so `index.html` is the landing page.

## Documents

- [INSTALL.md](./INSTALL.md): prerequisites, install, MCP setup, update, uninstall
- [QUICKSTART.md](./QUICKSTART.md): first source to first search
- [CLI.md](./CLI.md): CLI commands
- [SLASH-COMMANDS.md](./SLASH-COMMANDS.md): every `/llm-wiki:` command
- [CONFIGURATION.md](./CONFIGURATION.md): `config.json` reference
- [ENV.md](./ENV.md): environment variables
- [ADAPTERS.md](./ADAPTERS.md): ingest adapters
- [FILE-FORMATS.md](./FILE-FORMATS.md): page frontmatter and task files
- [WORKFLOWS.md](./WORKFLOWS.md): day-to-day vault workflows and troubleshooting
- [ETHOS.md](./ETHOS.md): principles for what belongs in a vault
- [ARCHITECTURE.md](./ARCHITECTURE.md) and [THREAT-MODEL.md](./THREAT-MODEL.md)
- [AGENTS.shared.md](./AGENTS.shared.md): source text for `AGENTS.md`, `CLAUDE.md` and the Cursor rule
- [NOTICE](../NOTICE): credits

## Website files

| Path | Role |
|------|------|
| `index.html` | Landing page |
| `css/style.css` | Styles |
| `assets/` | `readme-banner.png` and `logo-mark.svg` are used by the page and README; `logo-square.png` is the Cursor plugin logo; `logo.png` is the original artwork (see [NOTICE](../NOTICE)) |
| `favicon.ico`, `favicon-*.png`, `apple-touch-icon.png` | Icons linked from `index.html` |
| `.nojekyll` | Stops GitHub Pages running Jekyll |

## Enable Pages

In the repository, open Settings, then Pages. Choose "Deploy from a branch", branch `main`, folder `/docs`.
