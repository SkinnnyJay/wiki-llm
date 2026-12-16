"""`llm-wiki ingest`, `deps` and `security`: bringing outside content in."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ingest import security as secscan
from ingest.registry import adapter_map, run_ingest
from lib.config_loader import load_config
from lib.ingest_finish import post_ingest
from lib.paths import resolve_vault

from cli import defaults
from cli.arguments import IngestArgs, SecurityArgs


def cmd_ingest(args: argparse.Namespace) -> int:
    options = IngestArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    if options.list_adapters:
        for cls in adapter_map().values():
            print(f"  {cls.id:12} {cls.label}")
        return 0
    if not options.adapter_args:
        print("Usage: llm-wiki ingest <adapter> [adapter-args…]", file=sys.stderr)
        print("       llm-wiki ingest --list", file=sys.stderr)
        return 1
    adapter_id = options.adapter_args[0]
    rest = options.adapter_args[1:]
    try:
        result = run_ingest(vault, cfg, adapter_id, rest, force_adapter=options.force)
    except SystemExit as e:
        print(e, file=sys.stderr)
        c = e.code
        return int(c) if isinstance(c, int) else 1
    print(result.message)
    manual_tags = [tag.strip() for tag in options.tags.split(",") if tag.strip()]
    return post_ingest(
        vault,
        cfg,
        result.output_path,
        force=options.force,
        force_security=options.force_security,
        commit_body=result.commit_body,
        manual_tags=manual_tags,
    )


def cmd_deps(args: argparse.Namespace) -> int:
    """Fail fast if Vision PDF ingest deps are missing."""
    from ingest.adapters.pdf_vision import pdf_vision_preflight

    msg = pdf_vision_preflight()
    if msg:
        print(msg, file=sys.stderr)
        return 1
    print("PDF ingest deps: ok (pdf2image, anthropic, poppler, ANTHROPIC_API_KEY).")
    return 0


def cmd_security(args: argparse.Namespace) -> int:
    options = SecurityArgs.from_namespace(args)
    path = Path(options.file).resolve()
    if not path.is_file():
        print("Not a file:", path, file=sys.stderr)
        return 1
    text = path.read_text(encoding=defaults.ENCODING, errors=defaults.DECODE_ERRORS)
    r = secscan.scan_text(text)
    print(json.dumps(r.to_dict(), indent=2))
    return 0
