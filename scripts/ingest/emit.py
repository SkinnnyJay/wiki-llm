"""One place that turns fetched content into a raw/ document.

Every adapter ended with the same mkdir/write/IngestResult tail, but each invented
its own answer to "is this result usable?": web_playwright substituted a
placeholder for empty text, url wrote a header-only document silently,
web_firecrawl raised on an empty CLI response yet wrote the *error payload* as the
document body on the REST path, brave_search emitted a bare header for zero
results, and twitter passed unparsed CLI output through verbatim. All of them
then reported plain success, and the artifact flowed on into post_ingest to be
hashed, dedup-registered, tagged and committed as a legitimate source.

`degraded` makes "we wrote something, but it is not what was asked for" a value
rather than five inconsistent inline policies. The backend that produced the
document is recorded too: for adapters that choose one at runtime it is the single
most useful fact about the artifact, and it was being computed and thrown away.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from lib.paths import raw_destination

from ingest.base import IngestResult


@dataclass(frozen=True)
class RawEmission:
    body: str
    source: str
    backend: str
    degraded: str | None = None


class EmptyIngestError(SystemExit):
    """Nothing usable came back and the adapter did not say why."""


def emit_raw(vault: Path, rel: Path | str, emission: RawEmission) -> IngestResult:
    """Write one raw/ document and describe what actually happened."""
    if not emission.body.strip() and emission.degraded is None:
        raise EmptyIngestError(
            f"{emission.backend}: empty response for {emission.source} "
            "(nothing written). Pass a `degraded` reason to record it anyway."
        )

    dest = raw_destination(vault, rel)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(emission.body, encoding="utf-8")

    message = f"Wrote {dest.relative_to(vault)}"
    if emission.degraded:
        message += f" [degraded: {emission.degraded}]"

    commit_lines = [f"source: {emission.source}", f"backend: {emission.backend}"]
    if emission.degraded:
        commit_lines.append(f"degraded: {emission.degraded}")

    return IngestResult(dest, message, commit_body="\n".join(commit_lines))
