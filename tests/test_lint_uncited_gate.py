"""``compile.fail_on_uncited_claims`` must be enforceable on its own.

The uncited-claim check used to be nested inside ``if extract_claims:``, so the
documented default pair ``extract_claims: false`` + ``fail_on_uncited_claims: true``
silently enforced nothing. Extraction now runs for the check either way; writing
``outputs/claims.json`` stays gated on ``extract_claims``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

UNCITED_PAGE = "---\ntitle: Topic\n---\n# Topic\n\n- Uncited claim without raw path\n"


def _vault(tmp_path: Path, compile_cfg: dict[str, object]) -> Path:
    v = tmp_path / "llm-wiki"
    (v / "wiki").mkdir(parents=True)
    (v / "raw").mkdir()
    (v / "outputs").mkdir()
    (v / "config.json").write_text(
        json.dumps(
            {
                "version": 1,
                "compile": {"schema_required": False, **compile_cfg},
                "viewer": {"enabled": False},
                "git": {"enabled": False},
            }
        ),
        encoding="utf-8",
    )
    (v / "wiki" / "index.md").write_text("# Index\n\n- [[topic]]\n", encoding="utf-8")
    (v / "wiki" / "topic.md").write_text(UNCITED_PAGE, encoding="utf-8")
    return v


@pytest.mark.parametrize("extract_claims", [True, False])
def test_fail_on_uncited_claims_fires_regardless_of_extract_claims(
    tmp_path: Path, extract_claims: bool
) -> None:
    from lib.config_loader import load_config
    from lib.wiki_lint import lint_vault

    vault = _vault(
        tmp_path,
        {"extract_claims": extract_claims, "fail_on_uncited_claims": True},
    )
    report = lint_vault(vault, load_config(vault), check_schema=False)

    assert any(i["code"] == "uncited_claim" for i in report["issues"])
    assert report["ok"] is False


def test_claims_index_stays_gated_on_extract_claims(tmp_path: Path) -> None:
    from lib.config_loader import load_config
    from lib.wiki_lint import lint_vault

    vault = _vault(
        tmp_path,
        {"extract_claims": False, "fail_on_uncited_claims": True},
    )
    lint_vault(vault, load_config(vault), check_schema=False)

    assert not (vault / "outputs" / "claims.json").exists()


def test_no_claim_work_when_both_are_off(tmp_path: Path) -> None:
    from lib.config_loader import load_config
    from lib.wiki_lint import lint_vault

    vault = _vault(
        tmp_path,
        {"extract_claims": False, "fail_on_uncited_claims": False},
    )
    report = lint_vault(vault, load_config(vault), check_schema=False)

    assert not any(i["code"] == "uncited_claim" for i in report["issues"])
    assert not (vault / "outputs" / "claims.json").exists()
