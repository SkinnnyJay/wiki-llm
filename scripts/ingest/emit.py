"""One place that turns fetched content into a raw/ document.

`degraded` makes "we wrote something, but it is not what was asked for" a value
that the result carries, and the backend that produced the document is recorded
with it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from lib import text_formats
from lib.paths import raw_destination

from ingest.base import IngestResult
from ingest.constants import TEXT_ENCODING


@dataclass(frozen=True)
class RawEmission:
    body: str
    source: str
    backend: str
    degraded: str | None = None


class EmptyIngestError(SystemExit):
    """Nothing usable came back and the adapter did not say why."""


def write_document(dest: Path, text: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding=TEXT_ENCODING)


def wrote_message(vault: Path, dest: Path, suffix: str = "") -> str:
    return f"{text_formats.WROTE_PREFIX}{dest.relative_to(vault)}{suffix}"


def emit_raw(vault: Path, rel: Path | str, emission: RawEmission) -> IngestResult:
    """Write one raw/ document and describe what actually happened."""
    if not emission.body.strip() and emission.degraded is None:
        raise EmptyIngestError(
            f"{emission.backend}: empty response for {emission.source} "
            "(nothing written). Pass a `degraded` reason to record it anyway."
        )

    dest = raw_destination(vault, rel)
    write_document(dest, emission.body)

    message = wrote_message(vault, dest)
    if emission.degraded:
        message += f" [degraded: {emission.degraded}]"

    commit_lines = [f"source: {emission.source}", f"backend: {emission.backend}"]
    if emission.degraded:
        commit_lines.append(f"degraded: {emission.degraded}")

    return IngestResult(dest, message, commit_body="\n".join(commit_lines))
