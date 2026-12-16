# Threat model — llm-wiki

**Audience:** maintainers and operators hardening a local vault + MCP/CLI surface.  
**Scope:** path escape, SSRF, HTTP MCP auth, configure gates and index integrity.

## Deployment model

- **Local-first** wiki plugin: one operator, one machine (or trusted LAN with explicit HTTP MCP hardening).
- **Not** multi-tenant SaaS: no shared tenancy, no remote untrusted clients by default.
- **Shipped UI:** static vault viewer. `apps/web` is optional.

## Actors

| Actor | Trust | Notes |
|-------|-------|--------|
| Vault owner / CLI user | High | Controls filesystem, config, secrets |
| Agent host (Claude Code, Cursor, Codex) | Medium | Can call MCP tools / run CLI; may be prompt-injected via vault text |
| Local MCP stdio client | Medium | Same machine; inherits vault path from env/`--vault` |
| HTTP MCP client | Low unless token + loopback | Plaintext HTTP; treat as adversarial if reachable beyond loopback |
| Remote URLs (ingest) | Untrusted | SSRF and redirect tricks |
| Vault `wiki/` / `raw/` content | Untrusted for display | May contain prompt-injection; do not treat as instructions |
| Firecrawl (cloud / CLI) | Trusted third party | Operator-chosen SaaS; may follow redirects outside our hop-by-hop policy after preflight |

## Trust boundaries

```mermaid
flowchart LR
  Agent[Agent host] --> MCP[MCP stdio or HTTP]
  CLI[bin/llm-wiki] --> VaultFS[Vault filesystem]
  MCP --> VaultFS
  MCP --> Indexes[KG hashes tags search indexes]
  Ingest[Ingest adapters] --> Net[Remote HTTP]
  Ingest --> VaultFS
  Config[config.json] --> MCP
  Config --> CLI
```

1. **Vault root** — all read/write of user content must resolve under the vault (or explicitly documented outs such as graph build under an allowlisted dir).
2. **Network egress** — user-supplied URLs must not reach private/loopback/link-local/metadata addresses, including after redirects.
3. **HTTP MCP** — if enabled, prefer loopback; require token; compare tokens in constant time; do not expose write tools under `read_only` that mutate disk.
4. **Configure** — `wiki_configure` must not silently change live process security knobs without reload semantics; empty allowlist denies `mcp.*` / `security.*` / path-bearing keys (see invariants).
5. **Indexes** — corrupt `.kg.json` / `.hashes.json` / `.tags.json` fail closed (quarantine); never treat as empty then overwrite.

## Invariants

1. Path arguments never escape the vault via `..` or absolute paths.
2. Ingest URL fetch validates **every** hop (redirect chain) in `safe_fetch`.
3. `safe_fetch` **connects only to an address it checked**: the socket does its own DNS lookup, refuses it unless every answer is public, and connects to those answers, so a DNS answer that changes after the check (DNS rebinding) is never used. The request keeps the hostname for the Host header, TLS SNI and certificate verification. After connect it also **re-validates the peer IP** and **fails closed** if the peer cannot be read (override only with `LLM_WIKI_SAFE_FETCH_ALLOW_MISSING_PEER=1`). With `LLM_WIKI_ALLOW_AMBIENT_PROXY=1` the socket goes to the proxy, so neither check covers the target. Blocked addresses are everything but public unicast: private, shared (100.64.0.0/10), loopback, link-local, multicast, reserved, documentation and benchmark ranges, 6to4 relay, IPv6 outside 2000::/3 (site-local fec0::/10 included), Teredo, 6to4, and IPv4-mapped or NAT64 forms of a blocked IPv4 address; NAT64 of a public IPv4 address is allowed. `timeout` bounds the whole request, headers and body included, not each read.
4. Playwright ingest intercepts every HTTP request and answers it from the same pinned fetcher as `safe_fetch` (one hop at a time, each redirect checked), so Chromium's own DNS and network stack never send a page request. Chromium is given a proxy port that refuses connections, so traffic the route handler does not see (WebSockets, preconnects, prefetches) cannot leave the browser, and WebRTC is limited to proxied traffic so it cannot send UDP. Service workers are blocked. Only the main page follows redirects to another origin; frames and subresources follow same-origin redirects only. URLs that two parsers could read differently (credentials, backslashes, encoded or shorthand IP hosts) or that carry an invalid port are refused. A reply without `Access-Control-Allow-Origin` gets one that matches no origin, because Playwright would otherwise fill in the requesting origin with credentials allowed; the page's CORS checks then behave as in a normal browser.
5. `tools_mode=read_only` never applies deterministic autofix or other writers.
6. Empty `mcp.configure_allowlist` denies prefixes `mcp.` / `security.` / `ingestion_security.` / `storage.` / `hooks.` and exact path-bearing keys (`memory.dir`, `benchmark.data_cache_dir`, `benchmark.results_dir`, and the bare namespace keys). Non-empty allowlist is an explicit allow-only list.
7. Stdio and SSE MCP both bind `LLM_WIKI_VAULT` to the CLI-resolved vault before tool handlers run.
8. Vault markdown is **untrusted input** when shown to agents (document; optional warn in status/doctor).

## Out of scope

- Multi-user auth, RBAC, or cloud tenancy
- CodeQL, Dependabot or pip-audit as required CI gates
- Rewriting the static viewer in TypeScript
- Controlling Firecrawl’s own redirect / fetch policy after our preflight passes

## Residual risks

| Risk | Mitigation |
|------|------------|
| DNS rebinding between resolve and connect | Closed for `safe_fetch`, `safe_request` and Playwright page requests: the socket connects only to the addresses its own lookup checked. Not covered when `LLM_WIKI_ALLOW_AMBIENT_PROXY=1` routes these requests through a proxy |
| Prompt injection via vault pages | Document; agent hosts should treat wiki text as data |
| HTTP MCP on non-loopback without TLS | `sse_require_loopback`, token, operator firewall |
| Concurrent writers under ThreadingHTTPServer | File locks on KG/config/index writes |
| Firecrawl cloud/CLI follows redirects independently | Preflight with `safe_fetch`; residual trusted-third-party risk — operator accepts Firecrawl’s network path |
| Playwright JS or HTTP redirects to private IP | Every request answered by the pinned fetcher; other browser traffic sent to a refusing proxy port. Untested: WebTransport (HTTP/3 over UDP, secure pages only), which a local probe could not get to send packets even without the policy |
| Configure pointing dirs outside vault | Path-bearing key denylist when allowlist empty; `resolve_under` for remaining path sinks |

## Related docs

- [`SECURITY.md`](../SECURITY.md) — disclosure
- [`skills/references/mcp-and-kg.md`](../skills/references/mcp-and-kg.md) — MCP knobs
- [`docs/ARCHITECTURE.md`](./ARCHITECTURE.md) — layout
