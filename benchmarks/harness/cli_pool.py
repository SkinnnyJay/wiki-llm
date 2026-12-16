"""Long-lived Claude CLI workers for benchmark reranking."""

from __future__ import annotations

import json
import os
import re
import select
import signal
import subprocess
import sys
import threading
import time
from typing import Any

from benchmarks.keys import (
    CLAUDE_BINARY,
    CODEX_BINARY,
    CONTENT,
    INVOKE_CLAUDE_CLI,
    INVOKE_CODEX_CLI,
    MESSAGE,
    ROLE,
    ROLE_ASSISTANT,
    TEXT,
    WINDOWS,
)

MAX_TURN_FIELD_CHARS = 50000
MAX_SESSION_LINES = 8000
MIN_POLL_SECONDS = 0.1
MAX_POLL_SECONDS = 2.0
CLOSE_TIMEOUT_SECONDS = 5
NO_SESSION_FLAG = "--no-session-persistence"
STREAM_JSON = "stream-json"


def _default_rerank_cli_argv(invoke: str) -> list[str]:
    """Non-interactive defaults; override via ``rerank_llm.cli_argv`` in config."""
    if invoke == INVOKE_CLAUDE_CLI:
        return [CLAUDE_BINARY, "--print", "--tools", "", NO_SESSION_FLAG]
    if invoke == INVOKE_CODEX_CLI:
        return [
            CODEX_BINARY,
            "exec",
            "-s",
            "read-only",
            "--skip-git-repo-check",
            "-",
        ]
    return []


def _assistant_texts(event: dict[str, Any]) -> list[str]:
    """Every piece of reply text carried by one stream-json event."""
    chunks: list[str] = []
    message = event.get(MESSAGE)
    if isinstance(message, dict):
        content = message.get(CONTENT)
        if isinstance(content, str) and content.strip():
            if event.get("type") == ROLE_ASSISTANT:
                chunks.append(content.strip())
            if message.get(ROLE) == ROLE_ASSISTANT:
                chunks.append(content.strip())
    for key in (TEXT, "result", CONTENT):
        v = event.get(key)
        if isinstance(v, str) and v.strip() and len(v) < MAX_TURN_FIELD_CHARS:
            chunks.append(v.strip())
    return chunks


def _claude_stream_json_collect_text(lines: list[str]) -> str:
    """Best-effort extract assistant text from Claude ``--output-format stream-json`` lines."""
    chunks: list[str] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        chunks.extend(_assistant_texts(d))
    return "\n".join(chunks).strip()


class _ClaudeStreamWorker:
    """One long-lived Claude CLI process (stream-json) or one-shot fallback."""

    def __init__(self, stream_argv: list[str], oneshot_argv: list[str]) -> None:
        self._stream_argv = stream_argv
        self._oneshot_argv = oneshot_argv
        self._proc: subprocess.Popen[str] | None = None
        self._lock = threading.Lock()

    def close(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            try:
                if sys.platform != WINDOWS:
                    # Claude/Codex CLIs often spawn Node children; kill the whole group.
                    try:
                        os.killpg(os.getpgid(self._proc.pid), signal.SIGTERM)
                    except (OSError, ProcessLookupError):
                        self._proc.terminate()
                else:
                    self._proc.terminate()
                self._proc.wait(timeout=CLOSE_TIMEOUT_SECONDS)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    if sys.platform != WINDOWS and self._proc.poll() is None:
                        try:
                            os.killpg(os.getpgid(self._proc.pid), signal.SIGKILL)
                        except (OSError, ProcessLookupError):
                            self._proc.kill()
                    else:
                        self._proc.kill()
                except OSError:
                    pass
        self._proc = None

    def send(self, prompt: str, timeout_s: int) -> str | None:
        with self._lock:
            return self._send_locked(prompt, timeout_s)

    def _send_locked(self, prompt: str, timeout_s: int) -> str | None:
        # ``select`` on pipes is not portable on Windows; use one-shot CLI there.
        if sys.platform == WINDOWS:
            return self._oneshot(prompt, timeout_s)
        if self._proc is None or self._proc.poll() is not None:
            self._spawn_stream()
        if self._proc is not None and self._proc.stdin and self._proc.stdout:
            try:
                line = json.dumps({"type": "user_message", "content": prompt}) + "\n"
                self._proc.stdin.write(line)
                self._proc.stdin.flush()
            except (BrokenPipeError, OSError):
                self.close()
                self._proc = None
                return self._oneshot(prompt, timeout_s)
            out_lines: list[str] = []
            deadline = time.monotonic() + float(timeout_s)
            while time.monotonic() < deadline:
                remaining = max(MIN_POLL_SECONDS, deadline - time.monotonic())
                if self._proc.stdout is None:
                    break
                rlist, _, _ = select.select(
                    [self._proc.stdout], [], [], min(remaining, MAX_POLL_SECONDS)
                )
                if not rlist:
                    continue
                ln = self._proc.stdout.readline()
                if not ln:
                    break
                out_lines.append(ln.rstrip("\n"))
                text = _claude_stream_json_collect_text(out_lines)
                if text and re.search(r"\b\d+\b", text):
                    return text
                if len(out_lines) > MAX_SESSION_LINES:
                    break
            text = _claude_stream_json_collect_text(out_lines)
            if text.strip():
                return text
        return self._oneshot(prompt, timeout_s)

    def _spawn_stream(self) -> None:
        self.close()
        try:
            popen_kw: dict = {
                "args": self._stream_argv,
                "stdin": subprocess.PIPE,
                "stdout": subprocess.PIPE,
                "stderr": subprocess.PIPE,
                "text": True,
                "bufsize": 1,
                "env": os.environ.copy(),
            }
            if sys.platform != WINDOWS:
                popen_kw["start_new_session"] = True
            self._proc = subprocess.Popen(**popen_kw)
        except OSError:
            self._proc = None

    def _oneshot(self, prompt: str, timeout_s: int) -> str | None:
        try:
            proc = subprocess.run(
                self._oneshot_argv,
                input=prompt,
                text=True,
                capture_output=True,
                timeout=timeout_s,
                env=os.environ.copy(),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            print(f"[rerank] CLI error: {exc}", file=sys.stderr)
            return None
        raw = (proc.stdout or "").strip()
        if proc.returncode != 0 and not raw:
            raw = (proc.stderr or "").strip()
        return raw if raw else None


class PersistentCLIPool:
    """
    Round-robin pool of Claude CLI workers for benchmark reranking.

    Each worker keeps a ``stream-json`` session when possible; falls back to the
    same one-shot argv as :func:`_default_rerank_cli_argv` on parse/IPC failure.
    ``codex_cli`` is not supported here — use one-shot ``codex exec`` via
    :func:`rerank_paths_llm` instead.
    """

    def __init__(
        self,
        pool_size: int,
        *,
        invoke: str = INVOKE_CLAUDE_CLI,
        cli_argv: list[str] | None = None,
    ) -> None:
        self._invoke = invoke
        oneshot = list(cli_argv) if cli_argv else _default_rerank_cli_argv(invoke)
        if invoke != INVOKE_CLAUDE_CLI or not oneshot:
            self._workers: list[_ClaudeStreamWorker] = []
            return
        stream_argv = [oneshot[0]] + [
            "--print",
            "--input-format",
            STREAM_JSON,
            "--output-format",
            STREAM_JSON,
            "--verbose",
            "--tools",
            "",
            NO_SESSION_FLAG,
        ]
        n = max(1, int(pool_size))
        self._workers = [_ClaudeStreamWorker(stream_argv, oneshot) for _ in range(n)]
        self._rr = 0
        self._glob = threading.Lock()

    def invoke(self, prompt: str, timeout_s: int) -> str | None:
        """Return raw model text (stdout-like) or ``None`` on failure."""
        if not self._workers:
            return None
        with self._glob:
            w = self._workers[self._rr % len(self._workers)]
            self._rr += 1
        return w.send(prompt, timeout_s)

    def close(self) -> None:
        for w in self._workers:
            w.close()

    def __enter__(self) -> PersistentCLIPool:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
