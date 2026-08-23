from benchmarks.merge_driver.canonical import (
    apply_aliases,
    apply_object_aliases,
    fold_objects,
    fold_subjects,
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


def test_separator_variants_fold_together():
    # -, _, and / are all separator punctuation, not part of a version token.
    subs = ["DeepSeek V4 Flash 0731", "DeepSeek-V4-Flash-0731", "DeepSeek_V4_Flash_0731",
            "DeepSeek/V4/Flash/0731"]
    aliases = fold_subjects([_c(s) for s in subs])
    assert len({aliases[s] for s in subs}) == 1


def test_hyphen_vs_space_gpt_variants_fold_together():
    subs = ["GPT-5.6 Sol", "GPT 5.6 Sol", "GPT-5.6-Sol"]
    aliases = fold_subjects([_c(s) for s in subs])
    assert len({aliases[s] for s in subs}) == 1


def test_separator_folding_still_never_folds_distinct_checkpoints():
    subs = ["DeepSeek V4 Flash 0731", "DeepSeek-V4-Flash-0813"]
    aliases = fold_subjects([_c(s) for s in subs])
    assert aliases[subs[0]] != aliases[subs[1]]


def test_separator_folding_still_never_folds_distinct_dotted_versions():
    subs = ["GPT 5.6", "GPT 5.7"]
    aliases = fold_subjects([_c(s) for s in subs])
    assert aliases[subs[0]] != aliases[subs[1]]


def test_separator_folding_still_never_folds_distinct_dates():
    subs = ["Model X 2026-08-13", "Model X 2026-08-14"]
    aliases = fold_subjects([_c(s) for s in subs])
    assert aliases[subs[0]] != aliases[subs[1]]


def _o(object_: str) -> Claim:
    return Claim(subject="s", predicate="p", object=object_, source="s")


def test_object_spelling_variants_fold_together():
    # Same casefold+separator key as subjects: differ only by hyphen vs space.
    objs = ["open weights", "open-weights"]
    aliases = fold_objects([_o(o) for o in objs])
    assert len({aliases[o] for o in objs}) == 1


def test_object_folding_skips_numeric_values():
    aliases = fold_objects([_o("78.4"), _o("87.4")])
    assert aliases == {}


def test_apply_object_aliases_rewrites_objects_only():
    claims = [Claim(subject="open-weights", predicate="p", object="open-weights", source="s")]
    out = apply_object_aliases(claims, {"open-weights": "open weights"})
    assert out[0].object == "open weights"
    assert out[0].subject == "open-weights"     # subjects are untouched


def test_apply_object_aliases_leaves_unknown_objects_alone():
    out = apply_object_aliases([_o("Unmapped")], {"other": "Other"})
    assert out[0].object == "Unmapped"
