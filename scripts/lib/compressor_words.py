"""Abbreviations and stop words used by the lossy compressors."""

from __future__ import annotations

from lib.choices import DIFF
from lib.layout import DOCS_DIR

_DEFAULT_ABBREV: dict[str, str] = {
    "because": "bc",
    "should": "shd",
    "would": "wd",
    "could": "cd",
    "between": "btwn",
    "through": "thru",
    "without": "w/o",
    "function": "fn",
    "configuration": "cfg",
    "application": "app",
    "development": "dev",
    "environment": "env",
    "information": "info",
    "approximately": "approx",
    "authentication": "auth",
    "authorization": "authz",
    "implementation": "impl",
    "documentation": DOCS_DIR,
    "infrastructure": "infra",
    "repository": "repo",
    "database": "db",
    "message": "msg",
    "response": "resp",
    "request": "req",
    "different": DIFF,
    "important": "imp",
    "probably": "prob",
    "something": "sth",
    "everything": "evth",
}

_STOP_WORD_TEXT = """
the a an is are was were be been being have has had do does did will would could should may
might can to of in for on with at by from as into about between through during before after
above below up down out off over under again further then once here there when where why how all
each every both few more most other some such no nor not only own same so than too very just don
now and but or if while that this these those it its i we you he she they me him her us them my
your his our their what which who whom also much many like because since get got use used using
make made thing things way well really want need
"""

_STOP_WORDS = set(_STOP_WORD_TEXT.split())
