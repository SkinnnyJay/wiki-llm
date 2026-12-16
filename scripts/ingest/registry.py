from __future__ import annotations

import sys
from argparse import ArgumentParser
from pathlib import Path
from typing import Any

from ingest.adapters import ADAPTERS
from ingest.adapters._common import MODEL_FLAG
from ingest.adapters._worker_protocol import MAX_PAGES_FLAG
from ingest.base import Adapter, IngestResult
from ingest.config import integration_config, integration_enabled
from ingest.constants import FILE_ADAPTER_ID, OUT_FLAG, PDF_MARKER_ADAPTER_ID

LOCAL_PATH_ADAPTER_IDS = frozenset(
    {
        FILE_ADAPTER_ID,
        "pdf",
        "pdf-markitdown",
        PDF_MARKER_ADAPTER_ID,
        "pdf-mineru",
        "convo",
    }
)


def adapter_map() -> dict[str, type[Adapter]]:
    return {cls.id: cls for cls in ADAPTERS}


def get_adapter(adapter_id: str) -> Adapter | None:
    cls = adapter_map().get(adapter_id)
    return cls() if cls else None


def _split_pdf_argv(argv: list[str]) -> tuple[Any, list[str]]:
    parser = ArgumentParser(prog="llm-wiki ingest pdf", add_help=False, allow_abbrev=False)
    for flag in (OUT_FLAG, "--dpi", MODEL_FLAG):
        parser.add_argument(flag)
    parser.add_argument(MAX_PAGES_FLAG, type=int)
    return parser.parse_known_args(argv)


def run_ingest(
    vault: Path,
    cfg: dict[str, Any],
    adapter_id: str,
    argv: list[str],
    *,
    force_adapter: bool = False,
) -> IngestResult:
    if adapter_id == "pdf":
        from ingest.pdf_policy import resolve_pdf_adapter

        ns, rest = _split_pdf_argv(argv)
        pdf_path = next((Path(a) for a in rest if a and not a.startswith("-")), None)
        choice = resolve_pdf_adapter(cfg, pdf_path, max_pages=ns.max_pages)
        if choice.adapter_id != adapter_id:
            if choice.reason:
                # stdout belongs to JSON-RPC when the MCP server calls this.
                print(
                    f"  [pdf] {choice.reason}; using {choice.adapter_id}.",
                    file=sys.stderr,
                )
            adapter_id = choice.adapter_id
            # --dpi and --model are Vision-only; the other engines reject them.
            argv = rest
            if ns.out:
                argv += [OUT_FLAG, ns.out]
            if ns.max_pages is not None:
                argv += [MAX_PAGES_FLAG, str(ns.max_pages)]
    if not force_adapter and not integration_enabled(cfg, adapter_id):
        raise SystemExit(
            f"Adapter '{adapter_id}' is disabled in config.json integrations.{adapter_id}.enabled"
        )
    ad = get_adapter(adapter_id)
    if not ad:
        raise SystemExit(f"Unknown adapter: {adapter_id}. Try: llm-wiki ingest --list")
    slice_ = integration_config(cfg, adapter_id)
    warnings = type(ad).setup_checks(slice_)
    if warnings:
        print("Warnings:", *warnings, sep="\n  - ", end="\n", file=sys.stderr)
    return ad.run(vault, cfg, argv)
