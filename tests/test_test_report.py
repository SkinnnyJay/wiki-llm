"""Regression tests for executable-documentation report classification."""

from __future__ import annotations

from lib.test_report import _classify_argv


def test_report_skips_blocking_foreground_viewer_server() -> None:
    action, reason = _classify_argv(["build-og", "--serve"], network=False)

    assert action == "skip"
    assert "foreground" in reason


def test_report_runs_nonblocking_viewer_build() -> None:
    action, reason = _classify_argv(["build-og", "--serve-background"], network=False)

    assert action == "run"
    assert reason == ""


def test_bare_ingest_line_does_not_raise() -> None:
    """A doc fence containing just ``llm-wiki ingest`` used to IndexError and abort
    the whole report before any row was written."""
    action, reason = _classify_argv(["ingest"], network=False)

    assert action == "skip"
    assert "ingest" in reason


def test_integrations_validate_is_skipped_not_run() -> None:
    """``integrations validate`` exits 1 without keys, so it is always a skip; the
    later ``argv[1] in ("status", "validate")`` run-arm was unreachable."""
    for network in (False, True):
        action, reason = _classify_argv(["integrations", "validate"], network=network)
        assert action == "skip", network
        assert "adapter lacks keys" in reason

    assert _classify_argv(["integrations", "status"], network=False)[0] == "run"


def test_network_and_skip_carry_distinct_reasons() -> None:
    """Collapsing the two identical row-append blocks must not collapse the reasons."""
    net_action, net_reason = _classify_argv(["ingest", "url", "https://x"], network=False)
    skip_action, skip_reason = _classify_argv(["deps"], network=False)

    assert net_action == "network"
    assert skip_action == "skip"
    assert net_reason != skip_reason
    assert "--network" in net_reason

    assert _classify_argv(["ingest", "url", "https://x"], network=True)[0] == "run"
