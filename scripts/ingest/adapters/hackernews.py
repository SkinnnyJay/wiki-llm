from __future__ import annotations

import json
import re
import sys
import time
from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import Any, ClassVar
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from lib.http_defaults import USER_AGENT
from lib.paths import raw_destination

from ingest.adapters._common import LIMIT_FLAG, TEXT_KEY, item_title
from ingest.base import Adapter, AdapterMeta, IngestResult
from ingest.constants import OUT_FLAG
from ingest.emit import RawEmission, emit_raw

HN_API = "https://hacker-news.firebaseio.com/v0"
_ITEM_URL = re.compile(
    r"https?://news\.ycombinator\.com/item\?id=([0-9]{1,12})(?![0-9])", re.IGNORECASE
)
_ITEM_ID = re.compile(r"[0-9]{1,12}")
_ID_PARAM = re.compile(r"[?&]id=([0-9]{1,12})(?![0-9])")
_HN_REQUEST_GAP_S = 0.12
_REQUEST_TIMEOUT_S = 20
_DEPTH_STORIES = "stories"
_DEPTH_COMMENTS = "comments"


def _parse_item_ref(raw: str) -> int | None:
    """HN numeric id or item URL → id; else None."""
    s = raw.strip()
    if not s:
        return None
    if _ITEM_ID.fullmatch(s):
        return int(s)
    m = _ITEM_URL.search(s)
    if m:
        return int(m.group(1))
    m2 = _ID_PARAM.search(s)
    if m2:
        return int(m2.group(1))
    return None


def _get_json(url: str) -> Any:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(req, timeout=_REQUEST_TIMEOUT_S) as r:
            return json.loads(r.read().decode())
    except HTTPError as e:
        print(f"hackernews: HTTP {e.code} for {url}", file=sys.stderr)
        raise SystemExit(2) from e
    except URLError as e:
        print(f"hackernews: network error for {url}: {e.reason!r}", file=sys.stderr)
        raise SystemExit(2) from e


def _get_item(item_id: int) -> Any:
    return _get_json(f"{HN_API}/item/{item_id}.json")


def _plain_text(value: str | None) -> str:
    return (value or "").replace("<p>", "\n").replace("</p>", "\n")


def _arg_parser() -> ArgumentParser:
    p = ArgumentParser(prog="llm-wiki ingest hackernews")
    p.add_argument(
        "item",
        nargs="?",
        default=None,
        help=("Optional HN item id or item page URL (fetch this item only; omit for top stories)"),
    )
    p.add_argument(LIMIT_FLAG, type=int, default=10)
    p.add_argument(
        "--depth",
        choices=(_DEPTH_STORIES, _DEPTH_COMMENTS),
        default=_DEPTH_STORIES,
        help=(
            "stories: titles only; comments: one HTTP request per top-level comment "
            "(slow; progress on stderr)"
        ),
    )
    p.add_argument(
        "--comment-limit",
        type=int,
        default=12,
        help="Max top-level comments to fetch per story (depth=comments)",
    )
    p.add_argument(OUT_FLAG, type=Path, default=Path("research/hn-top.md"))
    return p


def _single_item(ns: Namespace) -> tuple[list[int], list[str]]:
    """Story ids and document header for an explicitly requested item."""
    single = _parse_item_ref(ns.item)
    if single is None:
        print(
            f"hackernews: could not parse item id or URL: {ns.item!r} "
            f"(use a number or e.g. https://news.ycombinator.com/item?id=NNN)",
            file=sys.stderr,
        )
        raise SystemExit(2)
    lines = [
        "# Hacker News item\n",
        f"**id:** {single}\n",
        f"Depth: {ns.depth}\n\n---\n\n",
    ]
    return [single], lines


def _top_stories(ns: Namespace) -> tuple[list[int], list[str]]:
    """Story ids and document header for the current top stories."""
    ids = _get_json(f"{HN_API}/topstories.json")[: ns.limit]
    lines = [
        "# Hacker News top stories\n",
        (
            f"Count: {len(ids)} (from topstories.json — see adapter notes; may differ "
            "from website order)\n"
        ),
        f"Depth: {ns.depth}\n\n---\n\n",
    ]
    return ids, lines


def _comment_lines(kids: list[int], story_id: int) -> list[str]:
    print(
        f"  hackernews: fetching {len(kids)} top-level comments for story id={story_id} …",
        file=sys.stderr,
        flush=True,
    )
    lines = ["### Top comments\n\n"]
    for cix, kid in enumerate(kids):
        if cix and cix % 5 == 0:
            print(
                f"  hackernews: comments {cix}/{len(kids)} (story id={story_id}) …",
                file=sys.stderr,
                flush=True,
            )
        time.sleep(_HN_REQUEST_GAP_S)
        c = _get_item(kid)
        if not c or c.get("deleted"):
            continue
        who = c.get("by") or "?"
        lines.append(f"- **{who}:** {_plain_text(c.get(TEXT_KEY))}\n\n")
    return lines


def _story_lines(story_id: int, ns: Namespace) -> list[str]:
    time.sleep(_HN_REQUEST_GAP_S)
    item = _get_item(story_id)
    if not item:
        return []
    url = item.get("url") or f"https://news.ycombinator.com/item?id={story_id}"
    lines = [
        f"## {item_title(item)}\n\n- **id:** {story_id}\n- **url:** {url}\n- **score:** "
        f"{item.get('score')}\n\n"
    ]
    if item.get(TEXT_KEY):
        lines.append(f"{_plain_text(item.get(TEXT_KEY))}\n\n")
    if ns.depth == _DEPTH_COMMENTS and item.get("kids"):
        lines.extend(_comment_lines(item["kids"][: ns.comment_limit], story_id))
    return lines


class HackerNewsAdapter(Adapter):
    id: ClassVar[str] = "hackernews"
    label: ClassVar[str] = "Fetch HN top stories or one item (id/URL) via Firebase API"
    META: ClassVar[AdapterMeta] = AdapterMeta(
        notes=(
            "Uses https://hacker-news.firebaseio.com/v0/ (no API key). "
            "topstories.json is the top ~500 story ids by rank — not identical to the visible "
            "front page order on news.ycombinator.com. "
            "--depth comments issues many sequential HTTP requests; expect tens of seconds."
        ),
    )

    def run(self, vault: Path, cfg: dict[str, Any], argv: list[str]) -> IngestResult:
        ns = _arg_parser().parse_args(argv)
        ids, lines = _top_stories(ns) if ns.item is None else _single_item(ns)
        total = len(ids)
        for idx, i in enumerate(ids):
            print(
                f"hackernews: story {idx + 1}/{total} (id={i}) …",
                file=sys.stderr,
                flush=True,
            )
            lines.extend(_story_lines(i, ns))
        dest = raw_destination(vault, ns.out)
        return emit_raw(
            vault,
            dest.relative_to(vault / "raw"),
            RawEmission(body="\n".join(lines), source="hacker-news", backend="hn-firebase"),
        )
