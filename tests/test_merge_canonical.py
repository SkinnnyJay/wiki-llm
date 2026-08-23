from benchmarks.merge_driver.canonical import (
    apply_aliases,
    fold_subjects,
    has_version_token,
)
from benchmarks.merge_driver.claims import Claim


def _c(subject: str) -> Claim:
    return Claim(subject=subject, predicate="p", object="o", source="s")


def test_case_variants_fold_together():
    aliases = fold_subjects([_c("Anthropic"), _c("anthropic"), _c("ANTHROPIC")])
    assert len({aliases[s] for s in ("Anthropic", "anthropic", "ANTHROPIC")}) == 1


def test_whitespace_variants_fold_together():
    aliases = fold_subjects([_c("GPT 5.6 Sol"), _c("GPT  5.6   Sol")])
    assert aliases["GPT 5.6 Sol"] == aliases["GPT  5.6   Sol"]


def test_checkpoint_variants_never_fold():
    subs = ["DeepSeek V4 Flash 0731", "DeepSeek V4 Flash 0813", "DeepSeek V4 Flash"]
    aliases = fold_subjects([_c(s) for s in subs])
    assert len({aliases[s] for s in subs}) == 3


def test_date_suffixed_subjects_never_fold():
    subs = ["Model X 2026-07-31", "Model X 2026-08-13"]
    aliases = fold_subjects([_c(s) for s in subs])
    assert aliases[subs[0]] != aliases[subs[1]]


def test_canonical_form_is_the_most_common_spelling():
    claims = [_c("Anthropic"), _c("Anthropic"), _c("anthropic")]
    assert fold_subjects(claims)["anthropic"] == "Anthropic"


def test_has_version_token():
    assert has_version_token("DeepSeek V4 Flash 0731")
    assert has_version_token("Model X 2026-08-13")
    assert has_version_token("GPT-5.6")
    assert not has_version_token("Anthropic")


def test_apply_aliases_rewrites_subjects_only():
    claims = [Claim(subject="anthropic", predicate="p", object="Anthropic", source="s")]
    out = apply_aliases(claims, {"anthropic": "Anthropic"})
    assert out[0].subject == "Anthropic"
    assert out[0].object == "Anthropic"     # objects are untouched


def test_apply_aliases_leaves_unknown_subjects_alone():
    out = apply_aliases([_c("Unmapped")], {"other": "Other"})
    assert out[0].subject == "Unmapped"


def test_canonical_form_tiebreak_is_alphabetical():
    """When two spellings of the same word have equal frequency, alphabetically first wins."""
    # Both "GPT-5" and "gpt-5" normalize to the same key and have equal count
    claims = [_c("GPT-5"), _c("gpt-5")]
    aliases = fold_subjects(claims)
    # "GPT-5" < "gpt-5" alphabetically, so GPT-5 should be canonical
    assert aliases["gpt-5"] == "GPT-5"
    assert aliases["GPT-5"] == "GPT-5"


def test_has_version_token_rejects_year():
    """A bare year like 1984 is not a version token."""
    assert not has_version_token("Founded in 1984")


def test_has_version_token_rejects_count():
    """A bare count like 500 is not a version token."""
    assert not has_version_token("Top 500 companies")


def test_has_version_token_accepts_compact_date():
    """Compact YYYYMMDD format is a version token."""
    assert has_version_token("20260813")
