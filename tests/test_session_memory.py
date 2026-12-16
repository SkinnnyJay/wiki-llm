"""Tests for session memory library."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from lib.config_loader import DEFAULTS, deep_merge  # noqa: I001
from lib import session_memory as mem


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    v = tmp_path / "llm-wiki"
    v.mkdir()
    cfg = deep_merge(
        DEFAULTS, {"memory": {"enabled": True, "dir": "raw/memory", "max_sessions": 0}}
    )
    (v / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    return v


def test_memory_save_and_log_round(vault: Path) -> None:
    cfg = json.loads((vault / "config.json").read_text())
    mem.memory_save(
        vault,
        cfg,
        "sess-abc",
        summary="Did work",
        tags=["research"],
    )
    p = mem.memory_dir(vault, cfg) / "sess-abc.md"
    assert p.is_file()
    mem.memory_log_round(vault, cfg, "sess-abc", message_preview="Hello round")
    text = p.read_text(encoding="utf-8")
    assert "Hello round" in text
    assert "Round 1" in text


def test_memory_log_preview_file_cli(vault: Path, tmp_path: Path) -> None:
    """--message-preview-file avoids shell quoting (multiline, quotes, box-drawing)."""
    prev = tmp_path / "preview.txt"
    tricky = 'SETUP\nwith "quotes"\nand ╔═╗ box\n'
    prev.write_text(tricky, encoding="utf-8")
    llm = REPO / "scripts" / "llm_wiki.py"
    env = os.environ.copy()
    p = str(REPO / "scripts")
    env["PYTHONPATH"] = p + os.pathsep + env.get("PYTHONPATH", "") if env.get("PYTHONPATH") else p
    r = subprocess.run(
        [
            sys.executable,
            str(llm),
            "--vault",
            str(vault),
            "memory",
            "log",
            "--session-id",
            "sess-file",
            "--message-preview-file",
            str(prev),
        ],
        cwd=str(REPO),
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    cfg = json.loads((vault / "config.json").read_text())
    out = (mem.memory_dir(vault, cfg) / "sess-file.md").read_text(encoding="utf-8")
    assert "quotes" in out
    assert "╔═╗" in out


def test_resolve_sessions_tag(vault: Path) -> None:
    cfg = json.loads((vault / "config.json").read_text())
    mem.memory_save(vault, cfg, "one", summary="a", tags=["foo"])
    mem.memory_save(vault, cfg, "two", summary="b", tags=["bar"])
    paths = mem._resolve_sessions(vault, cfg, tag="foo")
    assert len(paths) == 1
    assert paths[0].stem == "one"


def test_memory_recall_uses_scope(vault: Path) -> None:
    cfg = json.loads((vault / "config.json").read_text())
    mem.memory_save(vault, cfg, "x", summary="uniquekeywordxyz123")
    results = mem.memory_recall(vault, cfg, "uniquekeywordxyz123", limit=3)
    assert isinstance(results, list)


def test_auto_prune_respects_max_sessions(vault: Path) -> None:
    """Oldest session files removed after save when count exceeds memory.max_sessions."""
    import time

    cfg = json.loads((vault / "config.json").read_text())
    cfg["memory"]["max_sessions"] = 2
    (vault / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    cfg = json.loads((vault / "config.json").read_text())
    mem_root = mem.memory_dir(vault, cfg)
    base = time.time() - 400.0
    for i, sid in enumerate(["old", "mid", "new"]):
        p = mem_root / f"{sid}.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            f"---\nsession_id: {sid}\n---\n\n# {sid}\n",
            encoding="utf-8",
        )
        ts = base + i * 100.0
        os.utime(p, (ts, ts))
    mem.memory_save(vault, cfg, "trigger", summary="prune run")
    stems = {p.stem for p in mem_root.glob("*.md")}
    assert len(stems) == 2, stems
    assert "trigger" in stems
    assert "old" not in stems
    assert "mid" not in stems


def test_raw_validate_skips_memory(tmp_path: Path) -> None:
    v = tmp_path / "llm-wiki"
    v.mkdir()
    cfg = deep_merge(DEFAULTS, {"memory": {"enabled": True, "dir": "raw/memory"}})
    (v / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    raw_mem = v / "raw" / "memory"
    raw_mem.mkdir(parents=True)
    (raw_mem / "sess.md").write_text("---\ntags: x\n---\n\n# Hi\n", encoding="utf-8")
    import llm_wiki as lw

    args = type("Args", (), {"vault": str(v), "path": "memory/sess.md", "autofix": False})()
    code = lw.cmd_raw_validate(args)
    assert code == 0


def _seed(vault: Path, cfg: dict, names: list[str], tag: str = "work") -> None:
    for n in names:
        mem.memory_save(vault, cfg, n, summary=f"summary {n}", tags=[tag])


def test_prune_non_matching_session_id_deletes_nothing(vault: Path) -> None:
    """A filter that matches nothing must not widen to 'all sessions'."""
    cfg = json.loads((vault / "config.json").read_text())
    _seed(vault, cfg, ["sess-a", "sess-b", "sess-c"])
    out = mem.memory_prune(vault, cfg, session_id="sess-typo-nomatch")
    assert out["deleted"] == []
    assert len(list(mem.memory_dir(vault, cfg).glob("*.md"))) == 3


def test_prune_non_matching_tag_with_keep_deletes_nothing(vault: Path) -> None:
    cfg = json.loads((vault / "config.json").read_text())
    _seed(vault, cfg, ["sess-a", "sess-b", "sess-c"])
    out = mem.memory_prune(vault, cfg, tag="no-such-tag", keep=1)
    assert out["deleted"] == []
    assert len(list(mem.memory_dir(vault, cfg).glob("*.md"))) == 3


def test_prune_glob_deletes_only_matching(vault: Path) -> None:
    cfg = json.loads((vault / "config.json").read_text())
    _seed(vault, cfg, ["sess-a", "sess-b", "other-c"])
    out = mem.memory_prune(vault, cfg, session_id="sess-*")
    assert sorted(Path(p).stem for p in out["deleted"]) == ["sess-a", "sess-b"]
    remaining = sorted(p.stem for p in mem.memory_dir(vault, cfg).glob("*.md"))
    assert remaining == ["other-c"]


def test_prune_keep_retains_newest_of_filtered_pool(vault: Path) -> None:
    cfg = json.loads((vault / "config.json").read_text())
    _seed(vault, cfg, ["sess-a", "sess-b", "sess-c"])
    root = mem.memory_dir(vault, cfg)
    for i, n in enumerate(["sess-a", "sess-b", "sess-c"]):
        os.utime(root / f"{n}.md", (1_700_000_000 + i, 1_700_000_000 + i))
    out = mem.memory_prune(vault, cfg, keep=1)
    assert sorted(Path(p).stem for p in out["deleted"]) == ["sess-a", "sess-b"]
    assert [p.stem for p in root.glob("*.md")] == ["sess-c"]


def test_prune_dry_run_reports_without_unlinking(vault: Path) -> None:
    cfg = json.loads((vault / "config.json").read_text())
    _seed(vault, cfg, ["sess-a", "sess-b"])
    out = mem.memory_prune(vault, cfg, session_id="sess-*", dry_run=True)
    assert out["dry_run"] is True
    assert len(out["deleted"]) == 2
    assert len(list(mem.memory_dir(vault, cfg).glob("*.md"))) == 2


def test_prune_requires_a_selector(vault: Path) -> None:
    cfg = json.loads((vault / "config.json").read_text())
    _seed(vault, cfg, ["sess-a"])
    with pytest.raises(ValueError):
        mem.memory_prune(vault, cfg)


def test_recall_csv_filter_matches_multiple_stems(vault: Path) -> None:
    cfg = json.loads((vault / "config.json").read_text())
    mem.memory_save(vault, cfg, "sess-alpha", summary="alpha widget notes")
    mem.memory_save(vault, cfg, "sess-beta", summary="beta widget notes")
    mem.memory_save(vault, cfg, "other-one", summary="other widget notes")
    hits = mem.memory_recall(vault, cfg, "widget", session_id="sess-alpha,sess-b*", limit=10)
    stems = {r.path.split("/")[-1].removesuffix(".md") for r in hits}
    assert stems <= {"sess-alpha", "sess-beta"}
    assert "other-one" not in stems


def test_memory_show_unknown_session_cli_reports_without_traceback(vault: Path) -> None:
    llm = REPO / "scripts" / "llm_wiki.py"
    r = subprocess.run(
        [sys.executable, str(llm), "--vault", str(vault), "memory", "show", "no-such-session"],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 1
    assert "no memory for session: no-such-session" in r.stderr
    assert "Traceback" not in r.stderr
