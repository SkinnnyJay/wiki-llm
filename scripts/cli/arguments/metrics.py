"""Arguments for metrics and benchmarks."""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from cli import keys
from cli.arguments.choices import (
    BENCHMARK_COMMANDS,
    METRICS_COMMANDS,
    BenchmarkCommand,
    MetricsCommand,
)
from cli.arguments.readers import (
    _optional_bool,
    _optional_int,
    _optional_text,
    _optional_text_list,
    _required_text,
)


@dataclass(frozen=True)
class MetricsArgs:
    vault: str | None
    command: MetricsCommand
    key: str | None
    value: str | None
    meta: str | None
    tags: str | None
    since: str | None
    limit: int | None
    json_out: bool
    before: str | None
    yes: bool
    report_since: str | None
    report_key: str | None
    report_out: str | None
    summary_since: str | None
    summary_key: str | None
    summary_json: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> MetricsArgs:
        command = _required_text(args, "metrics_sub")
        if command not in METRICS_COMMANDS:
            raise ValueError(f"metrics_sub must be one of: {', '.join(METRICS_COMMANDS)}")
        return cls(
            vault=_optional_text(args, keys.VAULT),
            command=command,
            key=_optional_text(args, "key"),
            value=_optional_text(args, keys.VALUE),
            meta=_optional_text(args, keys.META),
            tags=_optional_text(args, keys.TAGS),
            since=_optional_text(args, keys.SINCE),
            limit=_optional_int(args, keys.LIMIT),
            json_out=_optional_bool(args, "metrics_json") or False,
            before=_optional_text(args, "before"),
            yes=_optional_bool(args, "yes") or False,
            report_since=_optional_text(args, "metrics_report_since"),
            report_key=_optional_text(args, "metrics_report_key"),
            report_out=_optional_text(args, "metrics_report_out"),
            summary_since=_optional_text(args, "metrics_summary_since"),
            summary_key=_optional_text(args, "metrics_summary_key"),
            summary_json=_optional_bool(args, "metrics_summary_json") or False,
        )


@dataclass(frozen=True)
class BenchmarkArgs:
    vault: str | None
    command: BenchmarkCommand
    suite: str | None
    backend: str | None
    compress: str | None
    limit: int | None
    top_k: int | None
    data: str | None
    no_metrics: bool
    peers: list[str] | None
    strict_peers: bool
    since: str | None
    json_out: bool
    history_limit: int | None
    compare_a: int | None
    compare_b: int | None
    analyze_suite: str | None
    failures_path: str | None
    analyze_json: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> BenchmarkArgs:
        command = _required_text(args, "benchmark_sub")
        if command not in BENCHMARK_COMMANDS:
            raise ValueError(f"benchmark_sub must be one of: {', '.join(BENCHMARK_COMMANDS)}")
        return cls(
            vault=_optional_text(args, keys.VAULT),
            command=command,
            suite=_optional_text(args, "benchmark_suite"),
            backend=_optional_text(args, "benchmark_backend"),
            compress=_optional_text(args, "benchmark_compress"),
            limit=_optional_int(args, "benchmark_limit"),
            top_k=_optional_int(args, "benchmark_top_k"),
            data=_optional_text(args, "benchmark_data"),
            no_metrics=_optional_bool(args, "benchmark_no_metrics") or False,
            peers=_optional_text_list(args, "benchmark_peer"),
            strict_peers=_optional_bool(args, "benchmark_strict_peers") or False,
            since=_optional_text(args, "benchmark_since"),
            json_out=_optional_bool(args, "benchmark_json") or False,
            history_limit=_optional_int(args, "benchmark_history_limit"),
            compare_a=_optional_int(args, "benchmark_compare_a"),
            compare_b=_optional_int(args, "benchmark_compare_b"),
            analyze_suite=_optional_text(args, "benchmark_analyze_suite"),
            failures_path=_optional_text(args, "benchmark_failures_path"),
            analyze_json=_optional_bool(args, "benchmark_analyze_json") or False,
        )
