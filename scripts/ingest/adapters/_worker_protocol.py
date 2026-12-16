"""Command line and stderr contract between the PDF adapters and their venv workers.

The workers run as scripts in their own virtual environments, where only this directory
is importable, so this module uses the standard library alone.
"""

from __future__ import annotations

import sys
from pathlib import Path

TEXT_ENCODING = "utf-8"
MAIN_MODULE = "__main__"
STORE_TRUE = "store_true"
PAGES_MARKER = "__PAGES__"
UNKNOWN_PAGES = "unknown"

OUT_FLAG = "--out"
MAX_PAGES_FLAG = "--max-pages"

NO_FORCE_OCR_FLAG = "--no-force-ocr"
STRIP_OCR_FLAG = "--strip-existing-ocr"
USE_LLM_FLAG = "--use-llm"
LLM_SERVICE_FLAG = "--llm-service"
OLLAMA_MODEL_FLAG = "--ollama-model"
OPENAI_MODEL_FLAG = "--openai-model"

CLAUDE = "claude"
GEMINI = "gemini"
OLLAMA = "ollama"
OPENAI = "openai"
LLM_SERVICES = (CLAUDE, GEMINI, OLLAMA, OPENAI)

ANTHROPIC_KEY_ENV = "ANTHROPIC_API_KEY"
GOOGLE_KEY_ENV = "GOOGLE_API_KEY"
OPENAI_KEY_ENV = "OPENAI_API_KEY"
MARKER_BLOCK_PROMPT_ENV = "LLM_WIKI_MARKER_BLOCK_PROMPT"

BACKEND_FLAG = "--backend"
LANG_FLAG = "--lang"
DEFAULT_MINERU_BACKEND = "pipeline"
MINERU_BACKENDS = (DEFAULT_MINERU_BACKEND, "vlm", "hybrid")


def emit_markdown(out: Path | None, text: str) -> None:
    """Write the worker's markdown to ``out``, or to stdout when there is none."""
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding=TEXT_ENCODING)
    else:
        sys.stdout.write(text)


def report_pages_or_unknown(pages: int) -> None:
    """Tell the parent how many pages were converted; zero means undetermined."""
    print(f"{PAGES_MARKER}:{pages if pages else UNKNOWN_PAGES}", file=sys.stderr, flush=True)
