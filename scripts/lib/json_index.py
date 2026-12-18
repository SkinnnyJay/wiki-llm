"""Shared helpers for on-disk JSON indexes that must fail closed when corrupt."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # Windows has no flock; threads stay serialized.
    fcntl = None

from lib.layout import TMP_DIR
from lib.text_formats import JSON_ROOT_ERROR, UTF8

_log = logging.getLogger("llm_wiki.json_index")


class CorruptIndexError(Exception):
    """Raised when an on-disk JSON index is unreadable or invalid."""

    def __init__(self, path: Path, message: str) -> None:
        self.path = path
        super().__init__(f"{path}: {message}")


def quarantine_corrupt(path: Path, exc: BaseException | None = None) -> Path:
    """
    Rename a corrupt index aside so a later write cannot silently wipe it.

    Returns the quarantine path.
    """
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    dest = path.with_name(f"{path.name}.corrupt.{ts}")
    n = 0
    while dest.exists():
        n += 1
        dest = path.with_name(f"{path.name}.corrupt.{ts}.{n}")
    try:
        os.replace(path, dest)
        _log.error(
            "Quarantined corrupt index %s -> %s (%s)",
            path,
            dest,
            exc or "invalid",
        )
    except OSError as e:
        _log.error("Failed to quarantine corrupt index %s: %s", path, e)
        raise CorruptIndexError(path, f"corrupt and could not quarantine: {e}") from e
    return dest


def load_json_object(
    path: Path,
    *,
    default_if_missing: dict[str, Any] | None = None,
    require_mapping: bool = True,
) -> dict[str, Any]:
    """
    Load a JSON object from disk.

    Missing file → ``default_if_missing`` (or {}).
    Corrupt / non-object → quarantine and raise CorruptIndexError (fail closed).
    """
    if default_if_missing is None:
        default_if_missing = {}
    if not path.exists():
        return dict(default_if_missing)
    try:
        raw = path.read_text(encoding=UTF8)
        data = json.loads(raw)
    except Exception as e:
        quarantine_corrupt(path, e)
        raise CorruptIndexError(path, f"invalid JSON ({e})") from e
    if require_mapping and not isinstance(data, dict):
        quarantine_corrupt(path, ValueError("not a JSON object"))
        raise CorruptIndexError(path, JSON_ROOT_ERROR)
    return data  # type: ignore[return-value]


def atomic_write_json(path: Path, data: Any) -> None:
    """Write JSON atomically via a unique sibling temp file.

    Keeps the target's file mode and writes through a symlinked target.
    """
    target = path.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=TMP_DIR)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding=UTF8) as handle:
            handle.write(json.dumps(data, indent=2, sort_keys=False, ensure_ascii=False) + "\n")
        if target.exists():
            tmp.chmod(target.stat().st_mode & 0o777)
        else:
            tmp.chmod(0o666 & ~_current_umask())
        os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _current_umask() -> int:
    mask = os.umask(0)
    os.umask(mask)
    return mask


class FileLock:
    """Reentrant lock for one process's threads and, where flock exists, other processes."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._thread_lock = threading.RLock()
        self._depth = 0
        self._handle: Any = None

    def __enter__(self) -> FileLock:
        self._thread_lock.acquire()
        if self._depth == 0 and fcntl is not None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._handle = self._path.open("a")
            fcntl.flock(self._handle, fcntl.LOCK_EX)
        self._depth += 1
        return self

    def __exit__(self, *_exc: object) -> None:
        self._depth -= 1
        if self._depth == 0 and self._handle is not None:
            self._handle.close()
            self._handle = None
        self._thread_lock.release()
