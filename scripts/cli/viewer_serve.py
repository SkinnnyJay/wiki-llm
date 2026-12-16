"""Serving the built viewer over loopback HTTP, in the foreground or detached."""

from __future__ import annotations

import subprocess
import sys
import webbrowser
from pathlib import Path

import lib.background_service as bgsvc

from cli import defaults
from cli.platform_process import windowless_options
from cli.viewer_service import (
    VIEWER_IDENTITY_NAME,
    VIEWER_KIND,
    _clear_viewer_files,
    _viewer_state,
)


def _http_server_command(port: int) -> list[str]:
    return [sys.executable, "-m", defaults.HTTP_SERVER_MODULE, str(port)]


def _open_in_browser(url: str) -> None:
    if not webbrowser.open(url):
        print(f"Could not open browser automatically; visit {url}", file=sys.stderr)


def _refuse_background(og_dir: Path, vault: Path, port: int) -> int | None:
    """Return an exit code when no new viewer may start, clearing dead records otherwise."""
    state = _viewer_state(vault, port)
    if state.status == defaults.STATUS_RUNNING and state.record is not None:
        print(
            f"Background viewer already running (PID {state.record.pid}). "
            "Stop with: llm-wiki build-og --stop-serving",
            file=sys.stderr,
        )
        return 1
    if state.status == defaults.STATUS_FOREIGN_PORT:
        print(f"Refusing to start: {state.detail}", file=sys.stderr)
        return 1
    if state.status in (defaults.STATUS_STALE, "legacy_record"):
        bgsvc.remove_record(vault, VIEWER_KIND)
        _clear_viewer_files(og_dir)
    return None


def _serve_background(og_dir: Path, port: int, url: str, open_browser: bool) -> int:
    vault = og_dir.parent.parent
    refused = _refuse_background(og_dir, vault, port)
    if refused is not None:
        return refused

    token = bgsvc.new_token()
    (og_dir / VIEWER_IDENTITY_NAME).write_text(token, encoding=defaults.ENCODING)
    proc = subprocess.Popen(
        args=_http_server_command(port),
        cwd=str(og_dir),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **windowless_options(),
    )
    try:
        bgsvc.write_record(
            vault,
            bgsvc.make_record(
                VIEWER_KIND,
                pid=proc.pid,
                host=defaults.LOOPBACK_HOST,
                port=port,
                vault=vault,
                token=token,
            ),
        )
    except OSError as e:
        # An unrecorded child is unmanageable; do not leave it running.
        proc.terminate()
        print(f"Could not record the viewer process, stopped it: {e}", file=sys.stderr)
        return 1
    print(
        f"Serving viewer → {url} (PID {proc.pid}; stop: llm-wiki build-og --stop-serving)",
    )
    if open_browser:
        _open_in_browser(url)
    return 0


def _serve_foreground(og_dir: Path, port: int, url: str, open_browser: bool) -> int:
    print(f"Serving viewer → {url} (Ctrl+C to stop)")
    if open_browser:
        # Start the server first so browser requests do not race the listener.
        proc = subprocess.Popen(_http_server_command(port), cwd=str(og_dir))
        _open_in_browser(url)
        try:
            return proc.wait()
        except KeyboardInterrupt:
            proc.terminate()
            proc.wait()
            print(file=sys.stderr)
            return 0
    try:
        return subprocess.run(
            _http_server_command(port),
            cwd=str(og_dir),
        ).returncode
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return 0


def _serve_viewer_http(og_dir: Path, port: int, *, background: bool, open_browser: bool) -> int:
    """Serve ``og_dir`` with ``python -m http.server`` (foreground or detached)."""
    if not og_dir.is_dir():
        print(f"Viewer directory missing: {og_dir}", file=sys.stderr)
        return 1
    url = defaults.http_url(defaults.LOOPBACK_HOST, port)
    serve = _serve_background if background else _serve_foreground
    return serve(og_dir, port, url, open_browser)
