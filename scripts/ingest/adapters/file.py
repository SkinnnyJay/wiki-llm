from __future__ import annotations

import shutil
from argparse import ArgumentParser
from pathlib import Path
from typing import Any, ClassVar

from lib.paths import raw_destination

from ingest.adapters._common import PATH_ARG, require_file
from ingest.base import Adapter, AdapterMeta, IngestResult
from ingest.constants import FILE_ADAPTER_ID, OUT_FLAG


class FileAdapter(Adapter):
    id: ClassVar[str] = FILE_ADAPTER_ID
    label: ClassVar[str] = "Copy or read local file into raw/"
    META: ClassVar[AdapterMeta] = AdapterMeta(
        notes="No API keys; enable in integrations.file if you use per-adapter gating.",
    )

    def run(self, vault: Path, cfg: dict[str, Any], argv: list[str]) -> IngestResult:
        p = ArgumentParser(prog="llm-wiki ingest file")
        p.add_argument(PATH_ARG, type=Path)
        p.add_argument(OUT_FLAG, type=Path, help="Relative path under raw/")
        ns = p.parse_args(argv)
        src = require_file(ns.path)
        dest = raw_destination(vault, ns.out) if ns.out else raw_destination(vault, Path(src.name))
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        return IngestResult(dest, f"Copied to {dest.relative_to(vault)}")
