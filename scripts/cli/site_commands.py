"""`llm-wiki graph` and `llm-wiki build-site`: generated HTML bundles."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from lib import git as vgit
from lib.config_loader import load_config
from lib.graphgen import build_graph_bundle
from lib.paths import resolve_vault
from lib.sitegen import build_site, site_is_stale

from cli import defaults, keys, words
from cli.arguments import BuildSiteArgs, GraphArgs
from cli.viewer_serve import _serve_viewer_http
from cli.viewer_service import cmd_stop_viewer_http, viewer_dir

DEFAULT_GRAPH_PORT = 8890
DEFAULT_VIEWER_PORT = 8765


def cmd_graph(args: argparse.Namespace) -> int:
    options = GraphArgs.from_namespace(args)
    return _cmd_graph(options)


def _cmd_graph(options: GraphArgs) -> int:
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    out = (
        options.out.resolve()
        if options.out
        else (vault / defaults.TMP_DIR / "llm-wiki-graph").resolve()
    )
    try:
        path = build_graph_bundle(vault, cfg, out, options.mode)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"Graph bundle → {path}")
    port = int((cfg.get(keys.GRAPH) or {}).get(keys.PORT) or DEFAULT_GRAPH_PORT)
    print(f"  python3 -m {defaults.HTTP_SERVER_MODULE} {port} --directory {path}")
    return 0


def cmd_graph_knowledge(args: argparse.Namespace) -> int:
    options = GraphArgs.from_namespace(args, mode_override=words.KNOWLEDGE)
    return _cmd_graph(options)


def _refuse_stop_flags(options: BuildSiteArgs) -> bool:
    if options.serve or options.serve_background or options.open_browser:
        print(
            "Cannot combine --stop-serving with --serve, --serve-background, or --open.",
            file=sys.stderr,
        )
        return True
    return False


def _snapshot_after_build(vault: Path, cfg: dict[str, Any]) -> None:
    if not cfg.get("git", {}).get("snapshot_after_build"):
        return
    try:
        pfx = vgit.prefix_for_phase(cfg, "build") or "[build]"
        msg = f"{pfx} wiki/.og static viewer"
        print(vgit.git_snapshot(vault, cfg, msg).message)
    except (vgit.GitDisabledError, vgit.GitRepoMissingError):
        pass
    except Exception as e:
        print("git snapshot (after build):", e, file=sys.stderr)


def _build_if_needed(vault: Path, cfg: dict[str, Any], if_stale: bool) -> Path:
    if if_stale and not site_is_stale(vault):
        print("Site is up-to-date; skipping build.")
        return viewer_dir(vault)
    out = build_site(vault, cfg)
    print(f"Built site → {out}")
    _snapshot_after_build(vault, cfg)
    return out


def cmd_build_site(args: argparse.Namespace) -> int:
    options = BuildSiteArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    if options.stop_serving:
        if _refuse_stop_flags(options):
            return 2
        return cmd_stop_viewer_http(vault)
    if options.open_browser and not (options.serve or options.serve_background):
        print("--open requires --serve or --serve-background.", file=sys.stderr)
        return 2
    cfg = load_config(vault)
    if (cfg.get(keys.VIEWER) or {}).get(keys.OG_BASE_URL):
        print(
            "Note: viewer.og_base_url is set but the static viewer does not emit "
            "Open Graph metadata; the value is unused.",
            file=sys.stderr,
        )
    serve = options.serve
    serve_bg = options.serve_background
    if serve and serve_bg:
        print("Note: --serve-background wins over --serve.", file=sys.stderr)
        serve = False
    viewer = cfg.get(keys.VIEWER) or {}
    if (serve or serve_bg) and viewer.get(keys.ENABLED) is False:
        print(
            "viewer.enabled is false; build skipped and cannot --serve. "
            "Enable the viewer or run without --serve/--serve-background.",
            file=sys.stderr,
        )
        return 1
    out = _build_if_needed(vault, cfg, options.if_stale)
    if serve or serve_bg:
        port = (
            options.port
            if options.port is not None
            else int(viewer.get(keys.PORT, DEFAULT_VIEWER_PORT))
        )
        return _serve_viewer_http(out, port, background=serve_bg, open_browser=options.open_browser)
    return 0
