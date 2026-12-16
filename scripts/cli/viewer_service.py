"""Identity, state and shutdown of the background static viewer."""

from __future__ import annotations

import contextlib
import sys
from http import HTTPStatus
from http.client import HTTPResponse
from pathlib import Path
from typing import cast
from urllib.error import HTTPError
from urllib.request import urlopen

import lib.background_service as bgsvc

from cli import defaults, keys

VIEWER_KIND = keys.VIEWER
#: Pre-record state file, kept only to detect and clean it up.
LEGACY_VIEWER_PID_NAME = ".viewer-http.pid"
#: Served by the viewer so that stop can prove the recorded PID is still ours.
VIEWER_IDENTITY_NAME = ".viewer-http.identity"


def viewer_dir(vault: Path) -> Path:
    return vault / defaults.WIKI_DIR / ".og"


def _viewer_identity_matches(record: bgsvc.ServiceRecord) -> bool | None:
    """None when nothing answered, so ownership is still unknown."""
    url = defaults.http_url(record.host, record.port) + VIEWER_IDENTITY_NAME
    try:
        with cast(HTTPResponse, urlopen(url, timeout=bgsvc.PROBE_TIMEOUT_SECONDS)) as response:
            return (
                response.status == HTTPStatus.OK
                and response.read().decode(defaults.ENCODING) == record.token
            )
    except (HTTPError, ValueError):
        return False
    except OSError:
        return None


def _clear_viewer_files(og_dir: Path) -> None:
    for path in (og_dir / LEGACY_VIEWER_PID_NAME, og_dir / VIEWER_IDENTITY_NAME):
        with contextlib.suppress(OSError):
            path.unlink()


def _viewer_state(vault: Path, port: int) -> bgsvc.ServiceState:
    return bgsvc.resolve_state(
        vault,
        VIEWER_KIND,
        host=defaults.LOOPBACK_HOST,
        port=port,
        legacy_present=bgsvc.legacy_files_present(viewer_dir(vault) / LEGACY_VIEWER_PID_NAME),
    )


def _stop_without_record(og_dir: Path) -> int:
    if bgsvc.legacy_files_present(og_dir / LEGACY_VIEWER_PID_NAME):
        _clear_viewer_files(og_dir)
        print(
            "Removed a legacy viewer record without terminating a process; "
            "restart the viewer if it is still running.",
            file=sys.stderr,
        )
        return 1
    print("No background viewer recorded for this vault.", file=sys.stderr)
    return 1


def _refuse_unverified(vault: Path, record: bgsvc.ServiceRecord) -> int | None:
    """Return an exit code unless the recorded PID is provably our viewer."""
    if Path(record.vault).resolve() != vault.resolve():
        print(
            f"Refusing to stop PID {record.pid}: its record names a different vault "
            f"({record.vault}).",
            file=sys.stderr,
        )
        return 1

    identity = _viewer_identity_matches(record)
    if identity is None:
        print(
            f"Could not reach the viewer to verify PID {record.pid}; "
            "left it running and kept its record. Retry in a moment.",
            file=sys.stderr,
        )
        return 1
    if not identity:
        bgsvc.remove_record(vault, VIEWER_KIND)
        _clear_viewer_files(viewer_dir(vault))
        print(
            f"Removed the viewer record without terminating process {record.pid}: "
            "its loopback identity did not match.",
            file=sys.stderr,
        )
        return 1
    return None


def cmd_stop_viewer_http(vault: Path) -> int:
    """Stop the background viewer recorded for this vault."""
    og_dir = viewer_dir(vault)
    record = bgsvc.read_record(vault, VIEWER_KIND)
    if record is None:
        return _stop_without_record(og_dir)

    if not bgsvc.pid_is_running(record.pid):
        bgsvc.remove_record(vault, VIEWER_KIND)
        print(f"Removed stale viewer record (process {record.pid} was not running).")
        return 0

    refused = _refuse_unverified(vault, record)
    if refused is not None:
        return refused

    if bgsvc.terminate_pid(record.pid):
        bgsvc.remove_record(vault, VIEWER_KIND)
        _clear_viewer_files(og_dir)
        print(f"Stopped viewer HTTP server (PID {record.pid}).")
        return 0
    print(f"Could not stop process {record.pid}.", file=sys.stderr)
    return 1
