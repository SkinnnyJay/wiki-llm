from pathlib import Path

from benchmarks.merge_driver.claims import parse_claim, read_claims, write_claims

GOOD = {
    "subject": "DeepSeek V4 Flash 0731",
    "predicate": "terminal_bench_2_1",
    "object": "82.7",
    "source_type": "vendor",
    "confidence": "stated",
    "quote": "Terminal Bench 2.1 82.7",
    "subject_ambiguous": False,
}


def test_parses_a_well_formed_claim():
    c = parse_claim(GOOD, source="raw/hn/2026-07-31/49119559-article.md")
    assert c.subject == "DeepSeek V4 Flash 0731"
    assert c.predicate == "terminal_bench_2_1"
    assert c.object == "82.7"
    assert c.source == "raw/hn/2026-07-31/49119559-article.md"


def test_rejects_multi_valued_structural_predicates():
    # These are kg rebuild's job and are skipped by conflict detection.
    for bad in ("mentions", "links_to", "tagged", "curated_by"):
        assert parse_claim({**GOOD, "predicate": bad}, source="s") is None


def test_rejects_missing_required_fields():
    for field in ("subject", "predicate", "object"):
        assert parse_claim({k: v for k, v in GOOD.items() if k != field}, source="s") is None


def test_rejects_empty_subject_or_object():
    assert parse_claim({**GOOD, "subject": "   "}, source="s") is None
    assert parse_claim({**GOOD, "object": ""}, source="s") is None


def test_normalises_predicate_to_snake_case():
    c = parse_claim({**GOOD, "predicate": "Terminal Bench 2.1"}, source="s")
    assert c.predicate == "terminal_bench_2_1"


def test_unknown_source_type_and_confidence_fall_back_to_conservative_values():
    c = parse_claim({**GOOD, "source_type": "wat", "confidence": "wat"}, source="s")
    assert c.source_type == "comment"      # least authoritative
    assert c.confidence == "unverified"    # least trusted


def test_subject_ambiguous_defaults_true_when_absent():
    # Absent means the extractor did not answer; assume ambiguous rather than
    # silently asserting a checkpoint-specific subject.
    c = parse_claim({k: v for k, v in GOOD.items() if k != "subject_ambiguous"}, source="s")
    assert c.subject_ambiguous is True


def test_jsonl_round_trip(tmp_path: Path):
    claims = [parse_claim(GOOD, source="s"), parse_claim({**GOOD, "object": "87.4"}, source="s")]
    p = tmp_path / "claims.jsonl"
    assert write_claims(p, claims) == 2
    back = read_claims(p)
    assert [c.object for c in back] == ["82.7", "87.4"]


def test_read_skips_unparseable_lines(tmp_path: Path):
    p = tmp_path / "claims.jsonl"
    p.write_text('{"broken\n{"subject":"a","predicate":"p","object":"o","source":"s"}\n')
    assert len(read_claims(p)) == 1


def test_falsy_object_values_survive():
    # Numeric 0, 0.0, and False are valid claims and must survive coercion to string.
    c_zero = parse_claim({**GOOD, "object": 0}, source="s")
    assert c_zero is not None
    assert c_zero.object == "0"

    c_float_zero = parse_claim({**GOOD, "object": 0.0}, source="s")
    assert c_float_zero is not None
    assert c_float_zero.object == "0.0"

    c_false = parse_claim({**GOOD, "object": False}, source="s")
    assert c_false is not None
    assert c_false.object == "False"


def test_none_object_is_rejected():
    # None means truly absent (not provided at all); it should be rejected.
    assert parse_claim({**GOOD, "object": None}, source="s") is None


def test_write_claims_is_atomic(tmp_path: Path):
    claims = [parse_claim(GOOD, source="s"), parse_claim({**GOOD, "object": "87.4"}, source="s")]
    p = tmp_path / "claims.jsonl"
    write_claims(p, claims)
    # Verify no temp file is left behind on success
    temp_files = list(tmp_path.glob(".*.tmp"))
    assert len(temp_files) == 0
    # Verify the file was written correctly
    back = read_claims(p)
    assert len(back) == 2
