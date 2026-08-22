"""One record type for the background HTTP services this CLI starts.

Two services had the same lifecycle problem solved twice, at very different
maturity levels:

* the static viewer (`build-site --serve-background`) kept **two** on-disk files —
  a PID record and a separate identity token — whose four presence combinations
  were all reachable. The identity probe ignored its own ``og_dir`` argument and
  only proved "something serves this port", so after PID reuse it could terminate
  an unrelated process. Both files lived inside the directory `teardown` deletes.
* `mcp start` kept **no** record at all and treated "a TCP port is bound" as proof
  of identity, so starting against vault A while a server for vault B was
  listening printed "already listening" and exited 0 — against the wrong vault.

One versioned record, one resolver, five explicit states.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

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
        if not isinstance(raw, dict) or raw.get("version") != RECORD_VERSION:
            return None
        try:
            pid, port = int(raw["pid"]), int(raw["port"])
            kind, host = str(raw["kind"]), str(raw["host"])
            vault, token = str(raw["vault"]), str(raw["token"])
        except (KeyError, TypeError, ValueError):
            return None
        if pid <= 0 or not 0 < port <= 65535 or not token:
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
    return vault / ".tmp" / f"{kind}.json"


def read_record(vault: Path, kind: ServiceKind) -> ServiceRecord | None:
    p = record_path(vault, kind)
    try:
        return ServiceRecord.parse(p.read_text(encoding="utf-8"))
    except OSError:
        return None


def write_record(vault: Path, record: ServiceRecord) -> Path:
    p = record_path(vault, record.kind)  # type: ignore[arg-type]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(record.to_json(), encoding="utf-8")
    return p


def remove_record(vault: Path, kind: ServiceKind) -> None:
    try:
        record_path(vault, kind).unlink()
    except OSError:
        pass


def pid_is_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            import ctypes

            k = ctypes.windll.kernel32  # type: ignore[attr-defined]
            handle = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not handle:
                return False
            k.CloseHandle(handle)
            return True
        except Exception:
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def terminate_pid(pid: int) -> bool:
    if sys.platform == "win32":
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
        if legacy_present:
            return ServiceState("legacy_record", None, "record predates the current format")
        if listening:
            return ServiceState(
                "foreign_port", None, f"{host}:{port} is in use by a process we did not start"
            )
        return ServiceState("not_running")

    if not pid_is_running(record.pid):
        return ServiceState("stale", record, f"process {record.pid} is not running")

    same_vault = Path(record.vault).resolve() == vault.resolve()
    same_endpoint = record.host == host and record.port == port
    if not same_vault:
        return ServiceState(
            "foreign_port", record, f"running for a different vault ({record.vault})"
        )
    if not same_endpoint:
        return ServiceState(
            "foreign_port",
            record,
            f"recorded at {record.host}:{record.port}, asked for {host}:{port}",
        )
    if not listening:
        return ServiceState("stale", record, f"process {record.pid} is alive but not listening")
    return ServiceState("running", record)


def new_token() -> str:
    from secrets import token_urlsafe

    return token_urlsafe(IDENTITY_TOKEN_BYTES)


def make_record(
    kind: ServiceKind, *, pid: int, host: str, port: int, vault: Path, token: str | None = None
) -> ServiceRecord:
    return ServiceRecord(
        version=RECORD_VERSION,
        kind=kind,
        pid=pid,
        host=host,
        port=port,
        vault=str(vault.resolve()),
        token=token or new_token(),
    )


def describe(state: ServiceState) -> str:
    if state.status == "running" and state.record:
        return f"already running (PID {state.record.pid}) at http://{state.record.host}:{state.record.port}/"
    if state.detail:
        return state.detail
    return state.status.replace("_", " ")


def legacy_files_present(*paths: Path) -> bool:
    return any(p.exists() for p in paths)


def as_dict(state: ServiceState) -> dict[str, Any]:
    return {
        "status": state.status,
        "detail": state.detail,
        "record": asdict(state.record) if state.record else None,
    }
