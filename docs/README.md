# GitHub Pages (`docs/`)

This folder is the **published site** when you enable GitHub Pages from the repo’s **`/docs`** directory.

**Doc convention (throughout `docs/`):** **Claude Code** (slash commands + skills) first, then the **`llm-wiki`** **CLI**, then **bash / shell** for scripts and automation.

**Start here**

- **[`INSTALL.md`](./INSTALL.md)** — install order: Claude Code → CLI → bash examples  
- **[`SLASH-COMMANDS.md`](./SLASH-COMMANDS.md)** — every **`/llm-wiki:…`** command, summaries, links to [`commands/`](../commands/) and CLI  
- **[`QUICKSTART.md`](./QUICKSTART.md)** — five-minute path with the same order  
- **[`INSPIRATION.md`](./INSPIRATION.md)** — credits, lineage, feature survey (Claude → CLI → bash)  
- **[`CLI.md`](./CLI.md)** — CLI reference + slash → CLI map  
- **[`CONFIGURATION.md`](./CONFIGURATION.md)** — `/llm-wiki:configure`, `llm-wiki configure -i`, then `config.json`  
- **[`ENV.md`](./ENV.md)** — environment variables  
- **[`PUBLISHING.md`](./PUBLISHING.md)** — enable Pages, marketplace smoke tests  

**What gets served**

- **`index.html`** at the site root — landing page (what it is, setup, commands, example, links).  
- **`css/style.css`** — styles for the landing page (design tokens: typography, colors, layout).  
- **`assets/`** — logos and images used by the HTML pages.  

**Behavior**

GitHub Pages uses **`docs/`** as the web root. There is **no** extra redirect: opening `https://<org>.github.io/<repo>/` serves **`index.html`**. **`favicon.ico`** is at the root of **`docs/`** so `/favicon.ico` resolves.

**Jekyll:** Keep an empty **`docs/.nojekyll`** file so GitHub Pages does not run Jekyll (static files and paths starting with `_` are served as-is).

---

## Enable Pages

1. Repo **Settings → Pages**  
2. **Build and deployment:** **Deploy from a branch**  
3. Branch: **`main`** (or your default), folder: **`/docs`**  
4. Save. The site URL is `https://<org>.github.io/<repo>/`

If you see a 404, wait a minute and hard-refresh.

---

## Editing the static site

| Path | Role |
|------|------|
| **`index.html`** | Landing page markup |
| **`css/style.css`** | Styles |
| **`assets/`** | **`logo.png`**, **`logo-square.png`**, **`readme-banner.png`**, **`logo-mark.svg`** |
| **`favicon.ico`**, **`favicon-16x16.png`**, **`favicon-32x32.png`**, **`apple-touch-icon.png`** | Icons linked from **`index.html`**; regenerate from **`assets/logo-square.png`** when the brand asset changes |
