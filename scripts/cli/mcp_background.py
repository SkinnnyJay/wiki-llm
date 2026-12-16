"""`llm-wiki mcp start`: ensure the HTTP (SSE) listener runs in the background."""

from __future__ import annotations

import argparse
import contextlib
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import lib.background_service as bgsvc
from lib import layout
from lib.config_loader import load_config
from lib.mcp_cli import cli_exit_if_mcp_disabled
from lib.paths import plugin_root, resolve_vault

from cli import defaults, flags, keys
from cli.mcp_options import mcp_endpoint
from cli.platform_process import detached_options, lock_file, unlock_file

MCP_CONNECT_TIMEOUT_SECONDS = 0.35
MCP_PROCESS_TERMINATE_TIMEOUT_SECONDS = 5.0
MCP_START_TIMEOUT_SECONDS = 15.0
MCP_START_POLL_INTERVAL_SECONDS = 0.15
MCP_KIND = "mcp-http"


@dataclass(frozen=True)
class _Listener:
    vault: Path
    host: str
    port: int

    @property
    def url(self) -> str:
        return defaults.http_url(self.host, self.port)


def _report_mcp_state(state: bgsvc.ServiceState, url: str) -> int | None:
    """Return an exit code when the state is already decided, else None.

    A bound port alone does not prove identity: it may be a foreign process or our
    own server running against a different vault.
    """
    if state.status == defaults.STATUS_RUNNING:
        print(f"MCP HTTP already listening — {url}")
        return 0
    if state.status == defaults.STATUS_FOREIGN_PORT:
        print(f"Refusing to start: {state.detail}", file=sys.stderr)
        return 1
    return None


def _mcp_tcp_listening(
    host: str,
    port: int,
    *,
    timeout: float = MCP_CONNECT_TIMEOUT_SECONDS,
) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _terminate_child_process(
    proc: subprocess.Popen,
    *,
    wait_s: float = MCP_PROCESS_TERMINATE_TIMEOUT_SECONDS,
) -> None:
    """Stop a child started for MCP HTTP; no-op if already exited."""
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=wait_s)
    except subprocess.TimeoutExpired:
        proc.kill()


@contextlib.contextmanager
def _start_lock(lock_path: Path) -> Iterator[None]:
    with open(lock_path, "a+", encoding=defaults.ENCODING) as lock_fd:
        try:
            lock_file(lock_fd)
            yield
        finally:
            unlock_file(lock_fd)


def _spawn_logged(
    cmd: list[str], root: Path, env: dict[str, str], log_path: Path
) -> subprocess.Popen:
    with open(log_path, "ab", buffering=0) as log_file:
        return subprocess.Popen(
            cmd,
            cwd=str(root),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            **detached_options(),
        )


def _record_listener(listener: _Listener, pid: int) -> None:
    try:
        bgsvc.write_record(
            listener.vault,
            bgsvc.make_record(
                MCP_KIND, pid=pid, host=listener.host, port=listener.port, vault=listener.vault
            ),
        )
    except OSError as e:
        print(
            f"Warning: could not record the MCP process: {e}",
            file=sys.stderr,
        )


def _await_listener(listener: _Listener, proc: subprocess.Popen, log_path: Path) -> int:
    deadline = time.monotonic() + MCP_START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if _mcp_tcp_listening(listener.host, listener.port):
            _record_listener(listener, proc.pid)
            print(f"Started MCP HTTP in background — {listener.url}")
            print(f"Log: {log_path}")
            return 0
        if proc.poll() is not None:
            print(
                f"MCP server exited immediately (exit code {proc.returncode}). See {log_path}",
                file=sys.stderr,
            )
            return 1
        time.sleep(MCP_START_POLL_INTERVAL_SECONDS)

    print(
        f"MCP did not become ready on {listener.host}:{listener.port} within "
        f"{MCP_START_TIMEOUT_SECONDS:g}s. See {log_path}",
        file=sys.stderr,
    )
    _terminate_child_process(proc)
    return 1


def _spawn_listener(listener: _Listener) -> int:
    root = plugin_root()
    script = root / defaults.SCRIPTS_DIR / layout.CLI_SCRIPT
    log_path = listener.vault / ".mcp-sse.log"
    env = os.environ.copy()
    env[defaults.VAULT_ENV] = str(listener.vault.resolve())

    cmd = [
        sys.executable,
        str(script),
        "mcp",
        "--transport",
        "sse",
        flags.PORT,
        str(listener.port),
        flags.HOST,
        listener.host,
    ]

    try:
        proc = _spawn_logged(cmd, root, env, log_path)
    except OSError as e:
        print(f"Failed to start MCP: {e}", file=sys.stderr)
        return 1
    return _await_listener(listener, proc, log_path)


def _resolve_listener_state(listener: _Listener) -> bgsvc.ServiceState:
    return bgsvc.resolve_state(listener.vault, MCP_KIND, host=listener.host, port=listener.port)


def _mcp_start_background(args: argparse.Namespace) -> int:
    """
    Ensure the HTTP (SSE) MCP listener is running: if nothing is bound on the
    configured host/port, spawn ``llm-wiki mcp --transport sse`` in the background.
    """
    vault = resolve_vault(override=getattr(args, keys.VAULT, None))
    cfg = load_config(vault)
    blocked = cli_exit_if_mcp_disabled(cfg)
    if blocked is not None:
        return blocked

    listener = _Listener(vault, *mcp_endpoint(args, cfg))
    decided = _report_mcp_state(_resolve_listener_state(listener), listener.url)
    if decided is not None:
        return decided

    with _start_lock(vault / ".mcp-sse-start.lock"):
        state = _resolve_listener_state(listener)
        decided = _report_mcp_state(state, listener.url)
        if decided is not None:
            return decided
        if state.status == defaults.STATUS_STALE:
            bgsvc.remove_record(vault, MCP_KIND)
        return _spawn_listener(listener)
