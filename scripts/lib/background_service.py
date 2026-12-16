"""One record type for the background HTTP services this CLI starts.

The static viewer (`build-site --serve-background`) and `mcp start` share it.
A bound port is not proof of identity, so each service keeps one versioned
record that resolves to one of five explicit states.
"""

from __future__ import annotations

import contextlib
import json
import os
import signal
import socket
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from lib.choices import FOREIGN_PORT, RUNNING, STALE
from lib.fields import HOST, KIND, VAULT, VERSION
from lib.layout import JSON_SUFFIX, TMP_DIR
from lib.text_formats import UTF8, WIN32_PLATFORM

MAX_PORT = 65535

RECORD_VERSION = 2
IDENTITY_TOKEN_BYTES = 24
PROBE_TIMEOUT_SECONDS = 0.5

ServiceKind = Literal["viewer", "mcp-http"]


@dataclass(frozen=True)
class ServiceRecord:
    """What we started, where, and for which vault."""

    version: int
    kind: str
    pid: int
    host: str
    port: int
    vault: str
    token: str

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=True) + "\n"

    @classmethod
    def parse(cls, text: str) -> ServiceRecord | None:
        try:
            raw = json.loads(text)
        except (ValueError, json.JSONDecodeError):
            return None
        if not isinstance(raw, dict) or raw.get(VERSION) != RECORD_VERSION:
            return None
        try:
            pid, port = int(raw["pid"]), int(raw["port"])
            kind, host = str(raw[KIND]), str(raw[HOST])
            vault, token = str(raw[VAULT]), str(raw["token"])
        except (KeyError, TypeError, ValueError):
            return None
        if pid <= 0 or not 0 < port <= MAX_PORT or not token:
            return None
        return cls(RECORD_VERSION, kind, pid, host, port, vault, token)


@dataclass(frozen=True)
class ServiceState:
    """Resolved status. Exactly one of the flags below is meaningful per status."""

    status: Literal["not_running", "legacy_record", "stale", "foreign_port", "running"]
    record: ServiceRecord | None = None
    detail: str = ""


def record_path(vault: Path, kind: ServiceKind) -> Path:
    """Records live outside any generated directory, so a rebuild cannot orphan one."""
    return vault / TMP_DIR / f"{kind}{JSON_SUFFIX}"


def read_record(vault: Path, kind: ServiceKind) -> ServiceRecord | None:
    p = record_path(vault, kind)
    try:
        return ServiceRecord.parse(p.read_text(encoding=UTF8))
    except OSError:
        return None


def write_record(vault: Path, record: ServiceRecord) -> Path:
    p = record_path(vault, record.kind)  # type: ignore[arg-type]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(record.to_json(), encoding=UTF8)
    return p


def remove_record(vault: Path, kind: ServiceKind) -> None:
    with contextlib.suppress(OSError):
        record_path(vault, kind).unlink()


def _windows_pid_is_running(pid: int) -> bool:
    try:
        import ctypes

        k = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = k.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        k.CloseHandle(handle)
        return True
    except Exception:
        return False


def pid_is_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == WIN32_PLATFORM:
        return _windows_pid_is_running(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def terminate_pid(pid: int) -> bool:
    if sys.platform == WIN32_PLATFORM:
        result = subprocess.run(
            ["taskkill", "/PID", str(pid), "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return result.returncode == 0
    try:
        os.kill(pid, signal.SIGTERM)
        return True
    except ProcessLookupError:
        return False


def port_is_listening(host: str, port: int, *, timeout: float = PROBE_TIMEOUT_SECONDS) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def resolve_state(
    vault: Path,
    kind: ServiceKind,
    *,
    host: str,
    port: int,
    legacy_present: bool = False,
) -> ServiceState:
    """Classify the service instead of collapsing it into one boolean.

    ``port_is_listening`` alone cannot distinguish "ours", "someone else's", and
    "ours but for a different vault" — which is how `mcp start` came to report
    success while pointed at the wrong vault.
    """
    record = read_record(vault, kind)
    listening = port_is_listening(host, port)

    if record is None:
        return _unrecorded_state(host, port, listening=listening, legacy_present=legacy_present)

    if not pid_is_running(record.pid):
        return ServiceState(STALE, record, f"process {record.pid} is not running")

    mismatch = _ownership_mismatch(record, vault, host, port)
    if mismatch is not None:
        return ServiceState(FOREIGN_PORT, record, mismatch)
    if not listening:
        return ServiceState(STALE, record, f"process {record.pid} is alive but not listening")
    return ServiceState(RUNNING, record)


def _unrecorded_state(
    host: str, port: int, *, listening: bool, legacy_present: bool
) -> ServiceState:
    if legacy_present:
        return ServiceState("legacy_record", None, "record predates the current format")
    if listening:
        return ServiceState(
            FOREIGN_PORT,
            None,
            f"{host}:{port} is in use by a process we did not start",
        )
    return ServiceState("not_running")


def _ownership_mismatch(record: ServiceRecord, vault: Path, host: str, port: int) -> str | None:
    """Why the live record is not the service that was asked for, if it is not."""
    if Path(record.vault).resolve() != vault.resolve():
        return f"running for a different vault ({record.vault})"
    if not (record.host == host and record.port == port):
        return f"recorded at {record.host}:{record.port}, asked for {host}:{port}"
    return None


def new_token() -> str:
    from secrets import token_urlsafe

    return token_urlsafe(IDENTITY_TOKEN_BYTES)


@dataclass(frozen=True)
class RecordFields:
    """Keyword fields accepted by ``make_record``."""

    pid: int
    host: str
    port: int
    vault: Path
    token: str | None = None


def make_record(kind: ServiceKind, **fields: Any) -> ServiceRecord:
    """Build a current-version record. ``fields`` are the ``RecordFields`` fields."""
    spec = RecordFields(**fields)
    return ServiceRecord(
        version=RECORD_VERSION,
        kind=kind,
        pid=spec.pid,
        host=spec.host,
        port=spec.port,
        vault=str(spec.vault.resolve()),
        token=spec.token or new_token(),
    )


def describe(state: ServiceState) -> str:
    if state.status == RUNNING and state.record:
        return (
            f"already running (PID {state.record.pid}) at "
            f"http://{state.record.host}:{state.record.port}/"
        )
    if state.detail:
        return state.detail
    return state.status.replace("_", " ")


def legacy_files_present(*paths: Path) -> bool:
    return any(p.exists() for p in paths)
