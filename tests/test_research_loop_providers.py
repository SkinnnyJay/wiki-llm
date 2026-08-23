"""An explicit ``providers: [...]`` list is the only place a provider typo can hide.

``providers`` bypasses ``_available_search_providers`` entirely, and the unknown-provider
branch used to print to stderr and ``continue`` with exit code 0 — while an unknown
task ``source`` returned 1. This pins the two to the same outcome.
"""

from __future__ import annotations

import json
from pathlib import Path


def _vault(tmp_path: Path, task: dict[str, object]) -> Path:
    v = tmp_path / "llm-wiki"
    (v / "raw").mkdir(parents=True)
    v.joinpath("config.json").write_text(
        json.dumps({"version": 1, "research_loop": {"enabled": True}}), encoding="utf-8"
    )
    v.joinpath("research-tasks.json").write_text(json.dumps({"tasks": [task]}), encoding="utf-8")
    return v


def _run(vault: Path) -> int:
    from lib.config_loader import load_config
    from lib.research_loop import run_research_loop

    return run_research_loop(vault, load_config(vault))


def test_unknown_provider_is_a_nonzero_exit(tmp_path: Path, capsys) -> None:
    vault = _vault(
        tmp_path,
        {
            "id": "t1",
            "run": True,
            "source": "search_multi",
            "query": "widgets",
            "providers": ["hackernewz"],  # typo
        },
    )

    assert _run(vault) == 1
    assert "hackernewz" in capsys.readouterr().err


def test_unknown_source_still_a_nonzero_exit(tmp_path: Path) -> None:
    """The behaviour the provider branch was inconsistent with."""
    vault = _vault(tmp_path, {"id": "t2", "run": True, "source": "not_a_source"})

    assert _run(vault) == 1
