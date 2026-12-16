"""Argparse definitions for the vault commands."""

from __future__ import annotations

import argparse

from cli import flags, keys
from cli.arguments import GIT_COMMANDS, boolean, port_number, positive_int
from cli.core_commands import cmd_build_site, cmd_configure, cmd_git, cmd_setup, cmd_teardown
from cli.ops_commands import cmd_interactive_configure
from cli.parsers.options import add_json_switch, add_switch


def _add_build_site_args(ap: argparse.ArgumentParser) -> None:
    add_switch(
        ap, "--if-stale", help="Only rebuild when wiki/ is newer than wiki/.og/wiki-data.json"
    )
    add_switch(ap, "--serve", help="After build, serve wiki/.og over HTTP (blocking; Ctrl+C stops)")
    add_switch(
        ap,
        "--serve-background",
        help="After build, start HTTP server in background (prints URL and PID)",
    )
    add_switch(
        ap, "--open", help="Open the viewer URL after starting --serve or --serve-background"
    )
    ap.add_argument(
        flags.PORT,
        type=port_number,
        default=None,
        metavar="PORT",
        help="Port for --serve / --serve-background (default: viewer.port in config, else 8765)",
    )
    add_switch(
        ap,
        "--stop-serving",
        help=(
            "Stop background HTTP server started with --serve-background (record: "
            "<vault>/.tmp/viewer.json)"
        ),
    )


def add_configure(sub: argparse._SubParsersAction) -> None:
    pc = sub.add_parser("configure", help="Write config.json")
    pc.add_argument("--wiki-root")
    pc.add_argument("--og-base-url", dest=keys.OG_BASE_URL)
    pc.add_argument("--viewer-enabled", dest="viewer_enabled", type=boolean)
    pc.add_argument("--git-enabled", dest="git_enabled", type=boolean)
    pc.add_argument("--research-enabled", dest="research_enabled", type=boolean)
    pc.add_argument("--security-enabled", dest="security_enabled", type=boolean)
    pc.add_argument(
        "--persona-name",
        dest="persona_name",
        help="Display name for the wiki (config persona.name, default Gennie)",
    )
    add_switch(pc, "-i", "--interactive")
    pc.set_defaults(
        func=lambda a: (
            cmd_interactive_configure() if getattr(a, "interactive", False) else cmd_configure(a)
        )
    )


def add_setup(sub: argparse._SubParsersAction) -> None:
    ps = sub.add_parser("setup", help="Scaffold vault from templates")
    ps.add_argument("--root", default=".", help="Project root containing llm-wiki/")
    # Distinct dest, or argparse copy-back clobbers the global --vault with this default.
    ps.add_argument(
        flags.VAULT,
        dest="setup_vault",
        metavar=flags.PATH_METAVAR,
        help="Vault directory (default: <root>/llm-wiki). Same as: llm-wiki --vault PATH setup …",
    )
    add_switch(ps, "-i", "--interactive", help="Force step-by-step wizard even in non-TTY")
    add_switch(ps, "--defaults", help="Skip wizard, use defaults")
    ps.set_defaults(func=cmd_setup)


def add_teardown(sub: argparse._SubParsersAction) -> None:
    pt = sub.add_parser("teardown", help="Remove generated artifacts (or --purge vault)")
    add_switch(pt, flags.DRY_RUN)
    add_switch(pt, "--purge")
    add_switch(pt, "--artifacts", help="Remove generated indexes without deleting raw/ or wiki/")
    add_switch(pt, "--yes")
    pt.set_defaults(func=cmd_teardown)


def add_build_site(sub: argparse._SubParsersAction) -> None:
    pb = sub.add_parser("build-site", help="Emit wiki-data.json + static viewer")
    _add_build_site_args(pb)
    pb.set_defaults(func=cmd_build_site)
    pbo = sub.add_parser("build-og", help="Alias for build-site")
    _add_build_site_args(pbo)
    pbo.set_defaults(func=cmd_build_site)


def add_git(sub: argparse._SubParsersAction) -> None:
    pg = sub.add_parser("git", help="Vault-scoped git")
    pg.add_argument(
        "git_cmd",
        choices=list(GIT_COMMANDS),
    )
    pg.add_argument("-n", type=positive_int, default=20)
    pg.add_argument(flags.SINCE)
    pg.add_argument("--grep")
    add_switch(pg, "--staged")
    pg.add_argument("-m", "--message")
    pg.add_argument(
        "--phase",
        default=None,
        metavar="PHASE",
        help="snapshot: prepend prefix for this phase; lifecycle: filter commits to this phase",
    )
    add_json_switch(
        pg, dest="lifecycle_json", help="lifecycle: print JSON (hash, subject, date, author, phase)"
    )
    pg.set_defaults(func=cmd_git)
