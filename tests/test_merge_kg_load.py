from pathlib import Path

from lib.knowledge_graph import get_kg_backend  # conftest puts scripts/ on sys.path

from benchmarks.merge_driver.claims import Claim
from benchmarks.merge_driver.kg_load import load_claims

CFG = {"knowledge_graph": {"enabled": True, "backend": "json"}}


def _c(subject, predicate, object_, **kw):
    base = dict(source="raw/x.md", confidence="stated", subject_ambiguous=False)
    base.update(kw)
    return Claim(subject=subject, predicate=predicate, object=object_, **base)


def test_loads_claims_as_triples(tmp_path: Path):
    counts = load_claims(tmp_path, CFG, [_c("A", "p", "1"), _c("B", "q", "2")])
    assert counts["added"] == 2
    triples = get_kg_backend(tmp_path, CFG).all_triples()
    assert {(t["s"], t["p"], t["o"]) for t in triples} == {("A", "p", "1"), ("B", "q", "2")}


def test_records_both_sides_of_a_contradiction(tmp_path: Path):
    # The whole reason this step bypasses the CLI: fact_check_on_add would
    # refuse the second fact and the conflict could never be detected.
    load_claims(tmp_path, CFG, [_c("GPT", "terminal_bench", "78.4"), _c("GPT", "terminal_bench", "87.4")])
    objects = {t["o"] for t in get_kg_backend(tmp_path, CFG).all_triples()}
    assert objects == {"78.4", "87.4"}


def test_conflict_is_then_detectable(tmp_path: Path):
    from lib.fact_checker import find_predicate_conflicts

    load_claims(tmp_path, CFG, [_c("GPT", "terminal_bench", "78.4"), _c("GPT", "terminal_bench", "87.4")])
    conflicts = find_predicate_conflicts(get_kg_backend(tmp_path, CFG).all_triples())
    assert len(conflicts) == 1
    assert set(conflicts[0]["objects"]) == {"78.4", "87.4"}


def test_skips_ambiguous_subjects(tmp_path: Path):
    counts = load_claims(tmp_path, CFG, [_c("Vague", "p", "1", subject_ambiguous=True)])
    assert counts["added"] == 0
    assert counts["skipped_ambiguous"] == 1


def test_skips_unverified_claims(tmp_path: Path):
    counts = load_claims(tmp_path, CFG, [_c("A", "p", "1", confidence="unverified")])
    assert counts["added"] == 0
    assert counts["skipped_unverified"] == 1


def test_duplicate_claims_in_one_call_are_deduped(tmp_path: Path):
    counts = load_claims(tmp_path, CFG, [_c("A", "p", "1"), _c("A", "p", "1")])
    assert counts["added"] == 1
    assert len(get_kg_backend(tmp_path, CFG).all_triples()) == 1


def test_is_idempotent(tmp_path: Path):
    claims = [_c("A", "p", "1")]
    load_claims(tmp_path, CFG, claims)
    load_claims(tmp_path, CFG, claims)
    assert len(get_kg_backend(tmp_path, CFG).all_triples()) == 1


def test_asserted_on_becomes_valid_from(tmp_path: Path):
    load_claims(tmp_path, CFG, [_c("A", "p", "1", asserted_on="2026-07-31")])
    assert get_kg_backend(tmp_path, CFG).all_triples()[0]["valid_from"] == "2026-07-31"
