"""Arguments for the graph bundle and static viewer."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from cli import keys
from cli.arguments.choices import GRAPH_MODES, GraphMode
from cli.arguments.readers import (
    _optional_int,
    _optional_path,
    _optional_text,
    _required_bool,
    _required_text,
)


@dataclass(frozen=True)
class GraphArgs:
    vault: str | None
    out: Path | None
    mode: GraphMode

    @classmethod
    def from_namespace(
        cls,
        args: argparse.Namespace,
        *,
        mode_override: GraphMode | None = None,
    ) -> GraphArgs:
        mode = mode_override or _required_text(args, "mode")
        if mode not in GRAPH_MODES:
            raise ValueError(f"mode must be one of: {', '.join(GRAPH_MODES)}")
        return cls(
            vault=_optional_text(args, keys.VAULT),
            out=_optional_path(args, "out"),
            mode=mode,
        )


@dataclass(frozen=True)
class BuildSiteArgs:
    vault: str | None
    if_stale: bool
    serve: bool
    serve_background: bool
    open_browser: bool
    port: int | None
    stop_serving: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> BuildSiteArgs:
        return cls(
            vault=_optional_text(args, keys.VAULT),
            if_stale=_required_bool(args, "if_stale"),
            serve=_required_bool(args, "serve"),
            serve_background=_required_bool(args, "serve_background"),
            open_browser=_required_bool(args, "open"),
            port=_optional_int(args, keys.PORT),
            stop_serving=_required_bool(args, "stop_serving"),
        )
