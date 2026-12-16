"""Background-service lifecycle: one record, five explicit states. A bound port is
never treated as proof of identity.
"""

from __future__ import annotations

from pathlib import Path

import lib.background_service as bgsvc
import pytest
from cli import viewer_service


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    v = tmp_path / "llm-wiki"
    (v / "wiki" / ".og").mkdir(parents=True)
    return v


def _record(
    vault: Path,
    *,
    pid: int = 4321,
    port: int = 8765,
    kind: str = "viewer",
    other_vault: Path | None = None,
) -> bgsvc.ServiceRecord:
    rec = bgsvc.make_record(kind, pid=pid, host="127.0.0.1", port=port, vault=other_vault or vault)
    bgsvc.write_record(vault, rec)
    return rec


def test_record_round_trips(vault: Path) -> None:
    rec = _record(vault)
    assert bgsvc.read_record(vault, "viewer") == rec


def test_record_lives_outside_the_served_directory(vault: Path) -> None:
    """Teardown removes the served directory, so the record lives outside it."""
    _record(vault)
    path = bgsvc.record_path(vault, "viewer")
    assert ".og" not in path.parts
    assert path.is_file()


@pytest.mark.parametrize(
    "text",
    ['{"version": 1, "pid": 1}', "not json", "[]", '{"version": 2, "pid": -1}', ""],
)
def test_malformed_records_parse_to_none(text: str) -> None:
    assert bgsvc.ServiceRecord.parse(text) is None


def test_state_not_running_without_a_record(vault: Path, monkeypatch) -> None:
    monkeypatch.setattr(bgsvc, "port_is_listening", lambda *a, **k: False)
    assert bgsvc.resolve_state(vault, "viewer", host="127.0.0.1", port=8765).status == "not_running"


def test_bound_port_with_no_record_is_foreign(vault: Path, monkeypatch) -> None:
    """A bound port with no record is not ours."""
    monkeypatch.setattr(bgsvc, "port_is_listening", lambda *a, **k: True)
    state = bgsvc.resolve_state(vault, "mcp-http", host="127.0.0.1", port=8891)
    assert state.status == "foreign_port"


def test_dead_pid_is_stale_not_running(vault: Path, monkeypatch) -> None:
    _record(vault)
    monkeypatch.setattr(bgsvc, "pid_is_running", lambda pid: False)
    monkeypatch.setattr(bgsvc, "port_is_listening", lambda *a, **k: True)
    assert bgsvc.resolve_state(vault, "viewer", host="127.0.0.1", port=8765).status == "stale"


def test_record_for_a_different_vault_is_foreign(vault: Path, tmp_path: Path, monkeypatch) -> None:
    """Another vault's server is not ours."""
    other = tmp_path / "other-vault"
    other.mkdir()
    _record(vault, other_vault=other)
    monkeypatch.setattr(bgsvc, "pid_is_running", lambda pid: True)
    monkeypatch.setattr(bgsvc, "port_is_listening", lambda *a, **k: True)
    state = bgsvc.resolve_state(vault, "viewer", host="127.0.0.1", port=8765)
    assert state.status == "foreign_port"
    assert "different vault" in state.detail


def test_alive_but_not_listening_is_stale(vault: Path, monkeypatch) -> None:
    _record(vault)
    monkeypatch.setattr(bgsvc, "pid_is_running", lambda pid: True)
    monkeypatch.setattr(bgsvc, "port_is_listening", lambda *a, **k: False)
    assert bgsvc.resolve_state(vault, "viewer", host="127.0.0.1", port=8765).status == "stale"


def test_matching_record_and_live_port_is_running(vault: Path, monkeypatch) -> None:
    _record(vault)
    monkeypatch.setattr(bgsvc, "pid_is_running", lambda pid: True)
    monkeypatch.setattr(bgsvc, "port_is_listening", lambda *a, **k: True)
    assert bgsvc.resolve_state(vault, "viewer", host="127.0.0.1", port=8765).status == "running"


def test_stop_without_a_record_reports_and_fails(vault: Path, capsys) -> None:
    assert viewer_service.cmd_stop_viewer_http(vault) == 1
    assert "no background viewer" in capsys.readouterr().err.lower()


def test_stop_never_terminates_a_legacy_record(vault: Path, monkeypatch, capsys) -> None:
    legacy = vault / "wiki" / ".og" / ".viewer-http.pid"
    legacy.write_text("4321\n", encoding="utf-8")
    terminated: list[int] = []
    monkeypatch.setattr(bgsvc, "terminate_pid", lambda pid: terminated.append(pid) or True)

    assert viewer_service.cmd_stop_viewer_http(vault) == 1
    assert terminated == []
    assert not legacy.exists()
    assert "legacy" in capsys.readouterr().err.lower()


def test_stop_removes_a_stale_record_without_killing(vault: Path, monkeypatch) -> None:
    _record(vault)
    terminated: list[int] = []
    monkeypatch.setattr(bgsvc, "pid_is_running", lambda pid: False)
    monkeypatch.setattr(bgsvc, "terminate_pid", lambda pid: terminated.append(pid) or True)

    assert viewer_service.cmd_stop_viewer_http(vault) == 0
    assert terminated == []
    assert bgsvc.read_record(vault, "viewer") is None


def test_stop_refuses_a_record_naming_another_vault(
    vault: Path, tmp_path: Path, monkeypatch, capsys
) -> None:
    """PID reuse plus a stale record must never kill an unrelated process."""
    other = tmp_path / "elsewhere"
    other.mkdir()
    _record(vault, other_vault=other)
    terminated: list[int] = []
    monkeypatch.setattr(bgsvc, "pid_is_running", lambda pid: True)
    monkeypatch.setattr(bgsvc, "terminate_pid", lambda pid: terminated.append(pid) or True)

    assert viewer_service.cmd_stop_viewer_http(vault) == 1
    assert terminated == []
    assert "different vault" in capsys.readouterr().err


def test_stop_terminates_our_own_live_viewer(vault: Path, monkeypatch) -> None:
    _record(vault)
    terminated: list[int] = []
    monkeypatch.setattr(bgsvc, "pid_is_running", lambda pid: True)
    monkeypatch.setattr(viewer_service, "_viewer_identity_matches", lambda record: True)
    monkeypatch.setattr(bgsvc, "terminate_pid", lambda pid: terminated.append(pid) or True)

    assert viewer_service.cmd_stop_viewer_http(vault) == 0
    assert terminated == [4321]
    assert bgsvc.read_record(vault, "viewer") is None


def test_stop_never_terminates_a_reused_pid(vault: Path, monkeypatch, capsys) -> None:
    _record(vault)
    terminated: list[int] = []
    monkeypatch.setattr(bgsvc, "pid_is_running", lambda pid: True)
    monkeypatch.setattr(viewer_service, "_viewer_identity_matches", lambda record: False)
    monkeypatch.setattr(bgsvc, "terminate_pid", lambda pid: terminated.append(pid) or True)

    assert viewer_service.cmd_stop_viewer_http(vault) == 1
    assert terminated == []
    assert bgsvc.read_record(vault, "viewer") is None
    assert "identity" in capsys.readouterr().err


def test_stop_keeps_the_record_when_the_viewer_does_not_answer(vault: Path, monkeypatch) -> None:
    _record(vault)
    terminated: list[int] = []
    monkeypatch.setattr(bgsvc, "pid_is_running", lambda pid: True)
    monkeypatch.setattr(viewer_service, "_viewer_identity_matches", lambda record: None)
    monkeypatch.setattr(bgsvc, "terminate_pid", lambda pid: terminated.append(pid) or True)

    assert viewer_service.cmd_stop_viewer_http(vault) == 1
    assert terminated == []
    assert bgsvc.read_record(vault, "viewer") is not None
