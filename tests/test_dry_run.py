"""``--dry-run`` must never create, change or delete anything."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LLM_WIKI = REPO / "scripts" / "llm_wiki.py"


def _vault(root: Path) -> Path:
    vault = root / "llm-wiki"
    for rel, text in {
        "config.json": json.dumps(
            {
                "wiki_root": "llm-wiki",
                "research_loop": {"enabled": True},
                "memory": {"enabled": True},
            }
        ),
        "research-tasks.json": json.dumps(
            {"tasks": [{"id": "t", "run": True, "source": "hackernews_top"}]}
        ),
        "wiki/page.md": "# Page\n",
        "wiki/.og/index.html": "<html></html>\n",
        "raw/.hashes.json": "{}",
        "raw/memory/sess-1.md": "# Session\n",
        ".kg.json": "{}",
    }.items():
        path = vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return vault


def _snapshot(root: Path) -> dict[str, tuple[bytes, int] | None]:
    return {
        p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
        if p.is_file()
        else None
        for p in root.rglob("*")
    }


@pytest.mark.parametrize(
    "argv",
    [
        ["teardown", "--dry-run"],
        ["teardown", "--artifacts", "--yes", "--dry-run"],
        ["teardown", "--purge", "--yes", "--dry-run"],
        ["teardown", "--purge", "--artifacts", "--yes", "--dry-run"],
        ["research-loop", "--dry-run"],
        ["memory", "prune", "--keep", "0", "--dry-run"],
    ],
    ids=" ".join,
)
def test_cli_dry_run_leaves_the_vault_untouched(tmp_path: Path, argv: list[str]) -> None:
    vault = _vault(tmp_path)
    before = _snapshot(tmp_path)

    result = subprocess.run(
        [sys.executable, str(LLM_WIKI), "--vault", str(vault), *argv],
        cwd=str(tmp_path),
        env={**os.environ, "LLM_WIKI_SKIP_DOTENV": "1", "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert _snapshot(tmp_path) == before


def test_purge_dry_run_names_what_it_would_remove(tmp_path: Path) -> None:
    vault = _vault(tmp_path)
    result = subprocess.run(
        [
            sys.executable,
            str(LLM_WIKI),
            "--vault",
            str(vault),
            "teardown",
            "--purge",
            "--yes",
            "--dry-run",
        ],
        cwd=str(tmp_path),
        env={**os.environ, "LLM_WIKI_SKIP_DOTENV": "1"},
        capture_output=True,
        text=True,
    )
    assert f"Would remove vault directory: {vault.resolve()}" in result.stdout
    assert "Removed" not in result.stdout


def test_lme_rerank_dry_run_creates_no_output_directory(tmp_path: Path) -> None:
    out_dir = tmp_path / "runs"
    result = subprocess.run(
        [
            sys.executable,
            str(REPO / "benchmarks" / "iterate_lme_rerank.py"),
            "--dry-run",
            "--iterations",
            "2",
            "--out-dir",
            str(out_dir),
        ],
        cwd=str(tmp_path),
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert not out_dir.exists()


def test_purge_refuses_a_directory_that_is_not_a_vault(tmp_path: Path) -> None:
    stray = tmp_path / "documents"
    stray.mkdir()
    (stray / "notes.txt").write_text("keep", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(LLM_WIKI), "--vault", str(stray), "teardown", "--purge", "--yes"],
        cwd=str(tmp_path),
        env={**os.environ, "LLM_WIKI_SKIP_DOTENV": "1"},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "not a vault" in result.stderr
    assert (stray / "notes.txt").read_text(encoding="utf-8") == "keep"


def _purge(vault: Path, cwd: Path, home: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(LLM_WIKI), "--vault", str(vault), "teardown", "--purge", "--yes"],
        cwd=str(cwd),
        env={**os.environ, "LLM_WIKI_SKIP_DOTENV": "1", "HOME": str(home)},
        capture_output=True,
        text=True,
    )


def test_purge_refuses_a_vault_that_contains_cwd_or_home(tmp_path: Path) -> None:
    vault = _vault(tmp_path)
    inner = vault / "wiki"
    result = _purge(vault, cwd=inner, home=tmp_path / "elsewhere")
    assert result.returncode == 1 and "contains" in result.stderr
    assert (vault / "config.json").is_file()
    result = _purge(vault, cwd=tmp_path, home=inner)
    assert result.returncode == 1 and "contains" in result.stderr
    assert (vault / "config.json").is_file()


def test_purge_refuses_a_config_that_is_not_a_vault_marker(tmp_path: Path) -> None:
    stray = tmp_path / "project"
    stray.mkdir()
    (stray / "config.json").write_text('{"name": "my-app"}', encoding="utf-8")
    (stray / "src.py").write_text("keep", encoding="utf-8")
    result = _purge(stray, cwd=tmp_path, home=tmp_path / "elsewhere")
    assert result.returncode == 1 and "not a vault" in result.stderr
    assert (stray / "src.py").is_file()


def _lookalike(root: Path, config: dict[str, object], dirs: tuple[str, ...]) -> Path:
    stray = root / "project"
    stray.mkdir()
    (stray / "config.json").write_text(json.dumps(config), encoding="utf-8")
    (stray / "src.py").write_text("keep", encoding="utf-8")
    for name in dirs:
        (stray / name).mkdir()
    return stray


@pytest.mark.parametrize(
    ("config", "dirs"),
    [
        ({"wiki_root": "llm-wiki"}, ("wiki",)),
        ({"wiki_root": "llm-wiki"}, ("raw",)),
        ({"name": "my-app"}, ("wiki", "raw")),
        ({"wiki_root": 7}, ("wiki", "raw")),
    ],
)
def test_purge_needs_the_vault_marker_and_both_directories(
    tmp_path: Path, config: dict[str, object], dirs: tuple[str, ...]
) -> None:
    stray = _lookalike(tmp_path, config, dirs)
    result = _purge(stray, cwd=tmp_path, home=tmp_path / "elsewhere")
    assert result.returncode == 1 and "not a vault" in result.stderr
    assert (stray / "src.py").is_file()
