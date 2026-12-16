"""wiki-llm retrieval benchmarks (LME, LoCoMo, ConvoMem).

Importing the package makes the ``scripts`` modules importable.
"""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))
