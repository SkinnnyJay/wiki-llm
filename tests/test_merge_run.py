import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from benchmarks.merge_driver.run import extract_all

ROW = {"subject": "S", "predicate": "terminal_bench_2_1", "object": "1",
       "source_type": "vendor", "confidence": "stated", "subject_ambiguous": False}


def _vault(tmp_path: Path, n: int) -> Path:
    v = tmp_path / "v"
    for i in range(n):
        p = v / "raw" / "hn" / "2026-07-31" / f"{i}-article.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("---\nhn_created_at: \"2026-07-31T00:00:00Z\"\n---\n\nbody\n")
    return v


def _stub(prompt, *, timeout_s=300):
    return json.dumps(ROW)


def test_extracts_every_document(tmp_path: Path):
    v = _vault(tmp_path, 5)
    counts = extract_all(v, tmp_path / "out", transport=_stub, workers=2)
    assert counts["documents"] == 5
    assert counts["claims"] == 5
    assert len(list((tmp_path / "out").glob("*.jsonl"))) == 5


def test_resumes_and_skips_completed_documents(tmp_path: Path):
    v = _vault(tmp_path, 5)
    out = tmp_path / "out"
    extract_all(v, out, transport=_stub, workers=2)
    counts = extract_all(v, out, transport=_stub, workers=2)
    assert counts["documents"] == 0
    assert counts["skipped_existing"] == 5


def test_limit_caps_documents(tmp_path: Path):
    v = _vault(tmp_path, 10)
    assert extract_all(v, tmp_path / "out", transport=_stub, workers=2, limit=3)["documents"] == 3


def test_a_failing_document_does_not_abort_the_run(tmp_path: Path):
    v = _vault(tmp_path, 4)
    calls = {"n": 0}

    def flaky(prompt, *, timeout_s=300):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("boom")
        return json.dumps(ROW)

    counts = extract_all(v, tmp_path / "out", transport=flaky, workers=1)
    assert counts["documents"] == 4
    assert counts["failed"] == 1


def test_transport_failure_leaves_no_claim_file_and_counts_as_failed(tmp_path: Path):
    v = _vault(tmp_path, 3)
    out = tmp_path / "out"

    def failing(prompt, *, timeout_s=300):
        return None

    counts = extract_all(v, out, transport=failing, workers=2)
    assert counts["documents"] == 3
    assert counts["failed"] == 3
    assert list(out.glob("*.jsonl")) == []


def test_transport_failure_does_not_permanently_skip_the_document_on_resume(tmp_path: Path):
    v = _vault(tmp_path, 3)
    out = tmp_path / "out"

    def failing(prompt, *, timeout_s=300):
        return None

    run1 = extract_all(v, out, transport=failing, workers=2)
    assert run1 == {"documents": 3, "claims": 0, "failed": 3, "skipped_existing": 0}

    run2 = extract_all(v, out, transport=_stub, workers=2)
    assert run2["documents"] == 3
    assert run2["skipped_existing"] == 0
    assert run2["claims"] == 3


def test_a_failing_write_does_not_abort_the_run(tmp_path: Path):
    from benchmarks.merge_driver.claims import write_claims

    v = _vault(tmp_path, 3)
    write_call_count = {"n": 0}

    def failing_write(path, claims):
        write_call_count["n"] += 1
        if write_call_count["n"] == 2:
            raise PermissionError("disk full")
        return write_claims(path, claims)

    with patch("benchmarks.merge_driver.run.write_claims", side_effect=failing_write):
        counts = extract_all(v, tmp_path / "out", transport=_stub, workers=1)
    assert counts["documents"] == 3
    assert counts["failed"] == 1


def test_load_all_folds_subjects_then_loads(tmp_path: Path):
    from lib.knowledge_graph import get_kg_backend

    from benchmarks.merge_driver.run import load_all

    claims_dir = tmp_path / "claims"
    claims_dir.mkdir()
    rows = [
        {"subject": "Anthropic", "predicate": "founded_year", "object": "2021",
         "source": "raw/a.md", "confidence": "stated", "subject_ambiguous": False},
        {"subject": "anthropic", "predicate": "ceo", "object": "Dario",
         "source": "raw/b.md", "confidence": "stated", "subject_ambiguous": False},
    ]
    (claims_dir / "d.jsonl").write_text("\n".join(json.dumps(r) for r in rows))

    cfg = {"knowledge_graph": {"enabled": True, "backend": "json"}}
    counts = load_all(tmp_path, claims_dir, cfg)
    assert counts["added"] == 2
    subjects = {t["s"] for t in get_kg_backend(tmp_path, cfg).all_triples()}
    assert subjects == {"Anthropic"}


def test_main_stdout_is_a_single_parseable_json_object(tmp_path: Path, capsys):
    from benchmarks.merge_driver.run import main

    v = _vault(tmp_path, 2)
    out = tmp_path / "out"

    class FakeProc:
        returncode = 0
        stdout = json.dumps(ROW)
        stderr = ""

    with patch("benchmarks.merge_driver.llm.subprocess.run", return_value=FakeProc()):
        rc = main(["--vault", str(v), "--out", str(out)])

    assert rc == 0
    captured = capsys.readouterr()
    parsed = json.loads(captured.out)
    assert parsed["documents"] == 2


def test_main_with_load_kg_stdout_is_a_single_parseable_json_object(tmp_path: Path, capsys):
    from benchmarks.merge_driver.run import main

    v = _vault(tmp_path, 2)
    out = tmp_path / "out"

    class FakeProc:
        returncode = 0
        stdout = json.dumps(ROW)
        stderr = ""

    with patch("benchmarks.merge_driver.llm.subprocess.run", return_value=FakeProc()):
        rc = main(["--vault", str(v), "--out", str(out), "--load-kg"])

    assert rc == 0
    captured = capsys.readouterr()
    parsed = json.loads(captured.out)
    assert parsed["added"] == 1


def test_duplicate_document_names_are_rejected_before_any_model_call(tmp_path: Path):
    v = tmp_path / "v"
    for folder in ("a", "b"):
        p = v / "raw" / folder / "notes.md"
        p.parent.mkdir(parents=True)
        p.write_text("body\n")

    def unexpected(prompt, *, timeout_s=300):
        raise AssertionError("model called")

    with pytest.raises(ValueError, match="notes"):
        extract_all(v, tmp_path / "out", transport=unexpected)


def test_main_fails_on_a_missing_vault(tmp_path: Path):
    from benchmarks.merge_driver.run import main

    assert main(["--vault", str(tmp_path / "nope"), "--out", str(tmp_path / "out")]) == 1


def test_main_fails_when_extraction_fails(tmp_path: Path):
    from benchmarks.merge_driver.run import main

    v = _vault(tmp_path, 2)
    proc = subprocess.CompletedProcess([], 1, stdout="error", stderr="")
    with patch("benchmarks.merge_driver.llm.subprocess.run", return_value=proc):
        assert main(["--vault", str(v), "--out", str(tmp_path / "out")]) == 1
