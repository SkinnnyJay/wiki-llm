import subprocess
from unittest.mock import patch

from benchmarks.merge_driver.llm import CLAUDE_ARGV, cli_transport, extract_jsonl


def test_argv_matches_the_repo_pattern():
    assert CLAUDE_ARGV == ["claude", "--print", "--tools", "", "--no-session-persistence"]


def test_parses_bare_jsonl():
    raw = '{"a": 1}\n{"a": 2}\n'
    assert extract_jsonl(raw) == [{"a": 1}, {"a": 2}]


FENCE = "`" * 3


def test_strips_code_fences():
    raw = f'{FENCE}json\n{{"a": 1}}\n{{"a": 2}}\n{FENCE}'
    assert extract_jsonl(raw) == [{"a": 1}, {"a": 2}]


def test_ignores_surrounding_prose():
    raw = 'Here are the claims:\n{"a": 1}\nHope that helps!\n'
    assert extract_jsonl(raw) == [{"a": 1}]


def test_accepts_a_json_array_instead_of_lines():
    assert extract_jsonl('[{"a": 1}, {"a": 2}]') == [{"a": 1}, {"a": 2}]


def test_strips_language_tag_from_fenced_json_array():
    raw = f'{FENCE}json\n[{{"a": 1}}, {{"a": 2}}]\n{FENCE}'
    assert extract_jsonl(raw) == [{"a": 1}, {"a": 2}]


def test_skips_malformed_lines_without_losing_good_ones():
    raw = '{"a": 1}\n{"broken\n{"a": 2}\n'
    assert extract_jsonl(raw) == [{"a": 1}, {"a": 2}]


def test_empty_input_returns_empty_list():
    assert extract_jsonl("") == []
    assert extract_jsonl("no json here at all") == []


def test_non_object_json_lines_are_dropped():
    assert extract_jsonl('[1, 2, 3]\n{"a": 1}\n') == [{"a": 1}]


def test_nonzero_exit_with_output_is_a_failure():
    proc = subprocess.CompletedProcess(CLAUDE_ARGV, 1, stdout="API Error: overloaded", stderr="")
    with patch("benchmarks.merge_driver.llm.subprocess.run", return_value=proc):
        assert cli_transport("prompt") is None
