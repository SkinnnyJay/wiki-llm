"""Build LLM rerank prompts and parse what the model sends back."""

from __future__ import annotations

import json
import re
from typing import Any

from benchmarks.harness.documents import half_excerpt_chars
from benchmarks.keys import CODEX_BINARY, CONTENT, EXCERPT_HEAD_TAIL, MESSAGE, TEXT

DEFAULT_MAX_PICKS = 5
ANSWER_PREFIXES = ("answer:", "indices:", "documents:")
CODE_FENCE = "```"


def _excerpt_for_llm_rerank(raw: str, max_chars: int, *, mode: str = EXCERPT_HEAD_TAIL) -> str:
    """Prefer head+tail so answers at the end of long chats are visible to the reranker."""
    raw = raw.replace("\n", " ").strip()
    if len(raw) <= max_chars or mode == "head":
        return raw[:max_chars]
    if mode == EXCERPT_HEAD_TAIL:
        half = half_excerpt_chars(max_chars)
        return raw[:half] + "\n ... \n" + raw[-half:]
    return raw[:max_chars]


def _llm_rerank_prompt(
    question: str, n: int, sessions_text: str, *, max_picks: int = DEFAULT_MAX_PICKS
) -> str:
    return (
        f"Question: {question}\n\n"
        f"You have {n} chat session excerpts labeled Document 1 … Document {n}. "
        f"Each excerpt may show only the start and end of a long session; facts may appear \
anywhere.\n"
        f"Pick the up to {max_picks} documents whose content is most likely to contain the \
information needed "
        f"to answer the question (including time references, names, events, preferences, or \
counts). "
        f"If the question is about a specific entity, date, or prior statement, prefer \
documents that "
        f"mention them explicitly over generic or tangentially related chats. "
        f"If several sessions are relevant, rank the most informative first.\n"
        f"Reply with ONLY comma-separated integers (document indices), best match first, "
        f"e.g. 5,2,12 or 7,3. No words, no explanation, no markdown.\n\n"
        f"{sessions_text}"
    )


def _agent_message(text: str) -> str | None:
    """The reply inside a JSON-lines ``agent_message`` event, if there is one."""
    for line in text.splitlines():
        line = line.strip()
        if '"agent_message"' in line:
            try:
                msg = json.loads(line)
                return (msg.get("msg", {}).get(MESSAGE, "") or "").strip()
            except (json.JSONDecodeError, AttributeError):
                pass
    return None


def _codex_transcript_lines(text: str) -> list[str]:
    """Lines of the answer block in ``[timestamp] codex`` CLI output."""
    answer_lines: list[str] = []
    in_answer = False
    for line in text.splitlines():
        stripped = line.strip()
        if re.match(r"^\[\d{4}-", stripped):
            if f"] {CODEX_BINARY}" in stripped.lower():
                in_answer = True
                continue
            if in_answer:
                break
            continue
        if stripped.startswith("--------") or stripped.startswith("workdir:"):
            continue
        if in_answer:
            answer_lines.append(stripped)
    return answer_lines


def _without_code_fence(text: str) -> str:
    lines = text.split("\n")
    if lines and lines[0].startswith(CODE_FENCE):
        lines = lines[1:]
    if lines and lines[-1].strip() == CODE_FENCE:
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _strip_rerank_model_output(text: str) -> str:
    """Strip fences, CLI chrome, and labels before parsing doc indices.

    Handles:
    - Markdown code fences (```...```)
    - Codex CLI output: ``[timestamp] codex\\n<answer>\\n[timestamp] tokens used:``
    - Leading labels like ``answer:`` / ``indices:``
    """
    t = (text or "").strip()
    if not t:
        return t
    if t.startswith("{"):
        message = _agent_message(t)
        if message is not None:
            return message
    if t.startswith("["):
        answer_lines = _codex_transcript_lines(t)
        if answer_lines:
            t = "\n".join(answer_lines).strip()
    if t.startswith(CODE_FENCE):
        t = _without_code_fence(t)
    if t.lower().startswith(ANSWER_PREFIXES):
        t = t.split(":", 1)[-1].strip()
    return t.strip()


def _parse_rerank_doc_indices(
    text: str, n: int, *, max_picks: int = DEFAULT_MAX_PICKS
) -> list[int]:
    picked: list[int] = []
    for tok in re.findall(r"\b\d+\b", text):
        idx = int(tok)
        if 1 <= idx <= n and idx not in picked:
            picked.append(idx)
        if len(picked) >= max_picks:
            break
    return picked


def _openai_chat_message_text(msg: dict[str, Any]) -> str:
    """Normalize OpenAI chat message content (string or multimodal parts)."""
    c = msg.get(CONTENT)
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        parts: list[str] = []
        for p in c:
            if isinstance(p, dict) and p.get("type") == TEXT:
                parts.append(str(p.get(TEXT, "")))
            elif isinstance(p, dict) and TEXT in p:
                parts.append(str(p[TEXT]))
        return "".join(parts)
    return ""
