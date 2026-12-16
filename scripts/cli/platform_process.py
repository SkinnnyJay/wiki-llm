"""The process and file-lock calls that differ between Windows and POSIX."""

from __future__ import annotations

import contextlib
import subprocess
import sys
import time
from typing import IO, Any

LOCK_RETRY_SECONDS = 0.05


if sys.platform == "win32":
    import msvcrt

    def lock_file(lock_fd: IO[str]) -> None:
        while True:
            try:
                lock_fd.seek(0)
                msvcrt.locking(lock_fd.fileno(), msvcrt.LK_LOCK, 1)
                break
            except OSError:
                time.sleep(LOCK_RETRY_SECONDS)

    def unlock_file(lock_fd: IO[str]) -> None:
        with contextlib.suppress(OSError):
            lock_fd.seek(0)
            msvcrt.locking(lock_fd.fileno(), msvcrt.LK_UNLCK, 1)

    def windowless_options() -> dict[str, Any]:
        """Popen options that keep a background server alive without a console window."""
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return {"creationflags": flags} if flags else {}

    def detached_options() -> dict[str, Any]:
        """Popen options that cut a background server loose from this process group."""
        return {
            "creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        }

else:
    import fcntl

    def lock_file(lock_fd: IO[str]) -> None:
        fcntl.flock(lock_fd.fileno(), fcntl.LOCK_EX)

    def unlock_file(lock_fd: IO[str]) -> None:
        with contextlib.suppress(OSError):
            fcntl.flock(lock_fd.fileno(), fcntl.LOCK_UN)

    def windowless_options() -> dict[str, Any]:
        """Popen options that keep a background server alive without a console window."""
        return {"start_new_session": True}

    def detached_options() -> dict[str, Any]:
        """Popen options that cut a background server loose from this process group."""
        return {"start_new_session": True}
