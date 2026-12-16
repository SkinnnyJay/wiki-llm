"""Knowledge graph, session memory, metrics, benchmarks, interactive configure."""

from __future__ import annotations

import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from cli.benchmark_commands import cmd_benchmark
from cli.benchmark_context import _benchmark_run_config
from cli.configure_commands import cmd_interactive_configure
from cli.kg_commands import cmd_kg
from cli.memory_commands import cmd_memory
from cli.metrics_commands import cmd_metrics

__all__ = [
    "_benchmark_run_config",
    "cmd_benchmark",
    "cmd_interactive_configure",
    "cmd_kg",
    "cmd_memory",
    "cmd_metrics",
]
