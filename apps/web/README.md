# `apps/web` — Agent desk (Vercel AI SDK + acpx + Claude Code)

Two-column UI: left **workspace explorer** (sessions / threads), right **chat** powered by the [Vercel AI SDK](https://sdk.vercel.ai/) (`useChat` + `DefaultChatTransport`) and **[AI Elements](https://elements.ai-sdk.dev/)** — composable chat primitives (`Conversation`, `Message` + `MessageResponse` with streaming markdown via Streamdown, `PromptInput`, `Suggestions`, etc.) installed under `src/components/ai-elements/` via `npx shadcn@latest add @ai-elements/...`.

The API route streams assistant output by running [`acpx`](https://github.com/openclaw/acpx) with `claude` (Claude Code over ACP) and `--format json`.

**System prompt:** Claude does not get a separate argv from acpx; the server **prepends** the markdown file `prompts/wiki-llm-chat-system.md` (wiki-llm context + Agent desk role) to each user turn in the temp file passed to `--file`. Override with `ACP_SYSTEM_PROMPT_PATH`, or disable with `ACP_SKIP_SYSTEM_PROMPT=1`.

Add more AI Elements components any time:

```bash
cd apps/web
npx shadcn@latest add @ai-elements/<component> --yes
```

## Prereqs

- Node 22.13+
- Claude Code installed and available to acpx (`acpx claude …` as in the acpx README)
- `npx acpx@0.26.0` working on the machine that runs Next.js

## Setup (localhost only)

This app is for a **trusted operator on loopback**. Do not expose it on a public interface without a separate threat review.

```bash
cd apps/web
cp .env.example .env.local
# Set ACP_WORKSPACE and ACP_WEB_TOKEN.
# Optionally set LLM_WIKI_PLUGIN_ROOT if the server cannot walk up to the plugin checkout.
npm install
npm run typecheck   # optional
npm run dev         # binds 127.0.0.1:3000
```

Open `http://127.0.0.1:3000` (not a LAN/public bind by default).

For a production-style local check (no Claude/acpx invocation), run:

```bash
npm run build
npm run test:http
```

`test:http` starts the built server on a temporary loopback port and verifies the
token, host, and invalid-request boundaries. It does not send a valid chat turn
or require credentials for Claude.

`ACP_WEB_TOKEN` is **required** and stays server-side (never a `NEXT_PUBLIC_` variable, never in the client bundle). On load the page calls `POST /api/session`, which sets an httpOnly, `SameSite=Strict` cookie of the form `exp.HMAC(secret, exp)` (24 h, expiry checked server-side). The request must carry the per-process nonce the page was rendered with (`x-acp-desk-nonce`), which a foreign origin cannot read; `/api/chat` and `/api/config` accept that cookie, or `Authorization: Bearer <token>` / `X-ACP-Web-Token` from scripts (SHA-256 + `crypto.timingSafeEqual`). Every route also rejects a non-loopback `Host` and any `Origin` whose host:port differs from `Host` (so a page on another localhost port cannot ride the cookie), cookie-authenticated calls need `Sec-Fetch-Site: same-origin`, and `/api/chat` accepts only `application/json`. The `acpx` child gets an allowlisted environment without `ACP_WEB_*`. The desk assumes a single-user machine: another local user can still read the page nonce or what the desk owner can read. `npm run test:http` greps `.next/static` to confirm the secret is not bundled.

## How it works

- **POST `/api/chat`** — Requires a valid web token and a well-formed message array plus a simple session identifier (`A-Z`, `a-z`, digits, `.`, `_`, `-`; 64 characters maximum) before resolving the wiki-llm plugin (`skills/wiki-setup/SKILL.md`) and vault state. If skills cannot be found, returns **503** until you set `LLM_WIKI_PLUGIN_ROOT` or `ACP_WORKSPACE` correctly; override with `ACP_WEB_SKIP_SKILL_CHECK=1` (not recommended). Then ensures `acpx claude sessions ensure --name …` and streams `npx acpx@0.26.0 --format json --cwd $ACP_WORKSPACE claude -s <session> --file <prompt>`. Each turn’s system payload includes **installed skill names** and paths so the model follows the same workflows as **`skills/*/SKILL.md`**.
- **GET `/api/config`** — Same token gate. Workspace display name, vault path, vault setup state, and plugin **preflight** (skill count, paths) for the sidebar.

Session names map to acpx `-s` parallel sessions; the UI keeps a lightweight “recent threads” list in memory (resets on refresh).

## Notes

- acpx is **alpha**; CLI output shapes may change — the NDJSON parser in `src/lib/acpx.ts` may need tweaks as upstream evolves.
- This app is **not** edge-compatible: the chat route uses Node `child_process` and `runtime = "nodejs"`.

## Status and trust boundary

This is an optional app, not part of the default plugin install. The server starts `acpx` and Claude with the configured `ACP_WORKSPACE`, so an authenticated request has the same authority as you have in that workspace. Run it only for yourself on localhost.
