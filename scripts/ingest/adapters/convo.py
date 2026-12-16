"""Ingest chat transcripts: normalize to exchange-pair markdown in raw/."""

from __future__ import annotations

from argparse import ArgumentParser
from pathlib import Path
from typing import Any, ClassVar

from lib.convo_miner import process_convo_file
from lib.paths import raw_destination

from ingest.adapters._common import PATH_ARG, require_file
from ingest.base import Adapter, AdapterMeta, IngestResult
from ingest.constants import OUT_FLAG
from ingest.emit import write_document


class ConvoAdapter(Adapter):
    id: ClassVar[str] = "convo"
    label: ClassVar[str] = "Normalize chat export / transcript to markdown (exchange pairs)"
    META: ClassVar[AdapterMeta] = AdapterMeta(
        notes="Enable integrations.convo in config.json to use.",
    )

    def run(self, vault: Path, cfg: dict[str, Any], argv: list[str]) -> IngestResult:
        p = ArgumentParser(prog="llm-wiki ingest convo")
        p.add_argument(PATH_ARG, type=Path, help="Transcript .txt, .md, or .jsonl")
        p.add_argument(OUT_FLAG, type=Path, help="Relative path under raw/ (default: stem.md)")
        ns = p.parse_args(argv)
        src = require_file(ns.path)
        md = process_convo_file(src)
        out = ns.out if ns.out else Path(f"{src.stem}.md")
        dest = raw_destination(vault, out)
        write_document(dest, md)
        return IngestResult(dest, f"Wrote normalized transcript to {dest.relative_to(vault)}")
