"""Every env var read by shipped code must be documented in docs/ENV.md.

`LLM_WIKI_MESSAGE_PREVIEW` was read by `llm-wiki memory log`, absent from both
docs/ENV.md and .env.example, and the session-memory section positively asserted
that no dedicated env var existed for that feature.
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
ENV_DOC = REPO / "docs" / "ENV.md"

# Host-injected or third-party names a user never sets in .env / ENV.md.
ALLOWED_UNDOCUMENTED = {
    "CURSOR_PLUGIN_ROOT",   # host-injected sibling of CLAUDE_PLUGIN_ROOT
    "PATH",
    "HOME",
    "PYTHONPATH",
    "PYTORCH_ENABLE_MPS_FALLBACK",  # subprocess tuning for the marker venv
    "VIRTUAL_ENV",
    "TMPDIR",
    "NO_COLOR",
    "TERM",
}


def _env_names_read_by(path: Path) -> set[str]:
    """Static scan for os.environ.get("X") / os.getenv("X") / os.environ["X"]."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError:  # pragma: no cover
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            is_get = (
                isinstance(f, ast.Attribute)
                and f.attr in {"get", "getenv"}
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            )
            if is_get:
                target = f.value
                base = getattr(target, "attr", getattr(target, "id", ""))
                if base in {"environ", "os"}:
                    names.add(node.args[0].value)
        elif isinstance(node, ast.Subscript):
            v = node.value
            if (
                isinstance(v, ast.Attribute)
                and v.attr == "environ"
                and isinstance(node.slice, ast.Constant)
                and isinstance(node.slice.value, str)
            ):
                names.add(node.slice.value)
    return names


def _all_env_names() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for py in sorted(SCRIPTS.rglob("*.py")):
        if ".tmp" in py.parts or "egg-info" in str(py):
            continue
        for name in _env_names_read_by(py):
            out.setdefault(name, set()).add(str(py.relative_to(REPO)))
    return out


def test_env_doc_exists() -> None:
    assert ENV_DOC.is_file()


def test_every_env_var_read_by_scripts_is_documented() -> None:
    doc = ENV_DOC.read_text(encoding="utf-8")
    undocumented = {
        name: sorted(sites)
        for name, sites in _all_env_names().items()
        if name not in ALLOWED_UNDOCUMENTED and name not in doc
    }
    assert not undocumented, (
        "env vars read by scripts/ but absent from docs/ENV.md:\n"
        + "\n".join(f"  {n}: {s}" for n, s in sorted(undocumented.items()))
    )


def test_every_tier_flag_is_documented() -> None:
    """docs/ENV.md must name each `smoke-test` tier flag alongside its RUN_* var.

    The env vars were all documented while `--codex` and `--rerank-smoke` were not,
    so two tiers were reachable only by exporting the variable by hand. The parity
    test in test_test_tiers.py pins marker/flag against the parser; this pins the
    same table against the docs a user actually reads.
    """
    import sys

    sys.path.insert(0, str(SCRIPTS))
    from lib.test_tiers import TIERS

    doc = ENV_DOC.read_text(encoding="utf-8")
    missing = [f"{t.env} / {t.flag}" for t in TIERS if t.flag not in doc or t.env not in doc]
    assert not missing, f"docs/ENV.md is missing tier rows for: {missing}"


def test_readme_testing_section_lists_every_tier_flag() -> None:
    """README's Testing section claims the opt-in tiers; it must name all of them.

    It listed --network/--claude/--only-contracts while five tiers existed, so two
    were reachable only by exporting the RUN_* variable by hand.
    """
    import sys

    sys.path.insert(0, str(SCRIPTS))
    from lib.test_tiers import TIERS

    readme = (REPO / "README.md").read_text(encoding="utf-8")
    start = readme.index("## Testing")
    section = readme[start : readme.index("## ", start + 3)]
    missing = [t.flag for t in TIERS if t.flag not in section]
    assert not missing, f"README Testing section omits tier flags: {missing}"
