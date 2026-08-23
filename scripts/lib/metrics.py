"""Optional operational metrics — append-only JSONL flat file."""
from __future__ import annotations

import json
import os
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lib.config_loader import resolve_storage_path

DEFAULT_MAX_FILE_SIZE_MB = 50
BYTES_PER_MEBIBYTE = 1_048_576


def _mapping_or_empty(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        return {}
    return {str(key): item for key, item in value.items()}


def _max_file_size_bytes(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return DEFAULT_MAX_FILE_SIZE_MB * BYTES_PER_MEBIBYTE
    try:
        size_mb = float(value)
    except ValueError:
        return DEFAULT_MAX_FILE_SIZE_MB * BYTES_PER_MEBIBYTE
    if size_mb < 0:
        return DEFAULT_MAX_FILE_SIZE_MB * BYTES_PER_MEBIBYTE
    return int(size_mb * BYTES_PER_MEBIBYTE)


def _atomic_write_text(path: Path, text: str) -> None:
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(text, encoding="utf-8")
    os.replace(temporary_path, path)


def _parse_metric_record(line: str) -> dict[str, object] | None:
    try:
        value: object = json.loads(line)  # pyright: ignore[reportAny] -- validated below
    except json.JSONDecodeError:
        return None
    return _mapping_or_empty(value) or None



def iter_metric_records(path: Path) -> "Iterator[tuple[str, dict[str, object] | None]]":
    """Yield ``(raw_line, parsed_or_None)`` for each non-blank line.

    ``clear()`` needs the raw text so it can preserve lines it could not parse,
    so the generator hands back both rather than only the parsed mapping.
    """
    try:
        with path.open(encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if not stripped:
                    continue
                yield stripped, _parse_metric_record(stripped)
    except OSError:
        return


def read_metric_records(
    path: Path,
    *,
    key: str | None = None,
    since: str | None = None,
    limit: int = 0,
) -> list[dict[str, Any]]:
    """Filtered metric records from ``path``.

    This was written twice: `MetricsRecorder.query` used `_parse_metric_record`
    (which rejects any non-mapping and coerces `ts` with `str()`), while
    `metrics_report.load_metrics_records` hand-rolled `json.loads` and compared
    `rec.get("ts", "")` directly. A line that is valid JSON but not an object --
    `[1,2]` -- was silently skipped by the first and raised AttributeError in the
    second, taking down `metrics summary`, `metrics report`, and
    `benchmark report/history/compare`. A numeric `ts` raised TypeError there too.
    """
    out: list[dict[str, Any]] = []
    for _raw, rec in iter_metric_records(path):
        if rec is None:
            continue
        if key and rec.get("key") != key:
            continue
        if since and str(rec.get("ts", "")) < since:
            continue
        out.append(rec)
    return out[-limit:] if limit > 0 else out


class MetricsRecorder:
    """Append-only JSONL metrics writer.  All methods are no-ops when disabled."""

    def __init__(self, vault: Path, cfg: dict[str, Any]):
        metrics_config = _mapping_or_empty(cfg.get("metrics"))
        self._enabled = metrics_config.get("enabled") is True
        self._max_bytes = _max_file_size_bytes(
            metrics_config.get("max_file_size_mb", DEFAULT_MAX_FILE_SIZE_MB)
        )
        # `enabled` gates *writes*. Disabling metrics must not also erase read
        # access to history already collected -- `cmd_metrics` used to work around
        # that by mutating the live config dict to force enabled=True before
        # calling query/stats/report.
        self._path = resolve_storage_path(vault, cfg, "metrics_db")
        if self._enabled:
            self._path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def enabled(self) -> bool:
        return self._enabled

    def record(
        self,
        key: str,
        value: float | str,
        *,
        meta: dict[str, Any] | None = None,
        tags: list[str] | None = None,
    ) -> None:
        if not self._enabled or self._path is None:
            return
        try:
            if self._path.exists() and self._path.stat().st_size >= self._max_bytes:
                return
        except OSError:
            pass
        entry: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "key": key,
            "value": value,
        }
        if meta:
            entry["meta"] = meta
        if tags:
            entry["tags"] = tags
        line = json.dumps(entry, separators=(",", ":"), default=str) + "\n"
        try:
            with self._path.open("a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass

    def query(
        self,
        *,
        key: str | None = None,
        since: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if self._path is None or not self._path.exists():
            return []
        return read_metric_records(self._path, key=key, since=since, limit=limit)

    def stats(self) -> dict[str, Any]:
        if self._path is None:
            return {"enabled": False}
        if not self._path.exists():
            return {"enabled": True, "path": str(self._path), "records": 0, "size_bytes": 0}
        size = 0
        count = 0
        keys: dict[str, int] = {}
        first_ts = ""
        last_ts = ""
        try:
            size = self._path.stat().st_size
            for _raw, rec in iter_metric_records(self._path):
                if rec is not None:
                    count += 1
                    k = str(rec.get("key", "?"))
                    keys[k] = keys.get(k, 0) + 1
                    ts = str(rec.get("ts", ""))
                    if not first_ts:
                        first_ts = ts
                    last_ts = ts
        except OSError:
            pass
        return {
            "enabled": True,
            "path": str(self._path),
            "records": count,
            "size_bytes": size,
            "keys": keys,
            "first_ts": first_ts,
            "last_ts": last_ts,
        }

    def clear(self, *, before: str | None = None) -> dict[str, Any]:
        """Truncate or prune entries older than *before* (ISO-8601 date prefix)."""
        if not self._enabled or self._path is None or not self._path.exists():
            return {"removed": 0}
        if before is None:
            removed = 0
            try:
                with self._path.open(encoding="utf-8") as f:
                    removed = sum(1 for ln in f if ln.strip())
            except OSError:
                pass
            _atomic_write_text(self._path, "")
            return {"removed": removed}
        kept: list[str] = []
        removed = 0
        try:
            for raw, rec in iter_metric_records(self._path):
                if rec is None:
                    # Unparseable lines are preserved verbatim, not silently dropped.
                    kept.append(raw + "\n")
                    continue
                if str(rec.get("ts", "")) < before:
                    removed += 1
                else:
                    kept.append(raw + "\n")
        except OSError:
            return {"removed": 0}
        _atomic_write_text(self._path, "".join(kept))
        return {"removed": removed}


class _NoopMetrics:
    """Drop-in replacement that silently discards all writes."""

    enabled = False

    def record(
        self,
        key: str,
        value: float | str,
        *,
        meta: dict[str, Any] | None = None,
        tags: list[str] | None = None,
    ) -> None:
        pass

    def query(
        self, *, key: str | None = None, since: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        return []

    def stats(self) -> dict[str, Any]:
        return {"enabled": False}

    def clear(self, *, before: str | None = None) -> dict[str, Any]:
        return {"removed": 0}


NOOP = _NoopMetrics()


def get_metrics(vault: Path, cfg: dict[str, Any]) -> MetricsRecorder | _NoopMetrics:
    if _mapping_or_empty(cfg.get("metrics")).get("enabled") is True:
        return MetricsRecorder(vault, cfg)
    return NOOP
