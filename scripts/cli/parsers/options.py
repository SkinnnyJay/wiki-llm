"""Argument shapes that several command groups declare."""

from __future__ import annotations

import argparse
from typing import Any

from lib import choices

from cli import flags, keys


def add_switch(parser: argparse.ArgumentParser, *names: str, **kwargs: Any) -> None:
    parser.add_argument(*names, action=choices.STORE_TRUE, **kwargs)


def add_json_switch(
    parser: argparse.ArgumentParser, *, dest: str = keys.JSON_OUT, help: str | None = None
) -> None:
    add_switch(parser, flags.JSON, dest=dest, help=help)


def add_json_output_switch(parser: argparse.ArgumentParser, *, dest: str = keys.JSON_OUT) -> None:
    add_json_switch(parser, dest=dest, help="Output as JSON")
