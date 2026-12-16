from __future__ import annotations

import json
import re
import shutil
import subprocess
from argparse import ArgumentParser
from http import HTTPStatus
from pathlib import Path
from typing import Any, ClassVar
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from lib import choices, fields
from lib.http_defaults import USER_AGENT
from lib.paths import raw_destination

from ingest.adapters._common import LIMIT_FLAG, TEXT_KEY
from ingest.adapters._worker_protocol import STORE_TRUE
from ingest.base import Adapter, AdapterMeta, IngestResult
from ingest.config import api_key_env_name
from ingest.constants import INTEGRATIONS_KEY, OUT_FLAG
from ingest.emit import write_document, wrote_message

_FXTW_API = "https://api.fxtwitter.com"
_ADAPTER_ID = "twitter"
_TOKEN_ENV = "TWITTER_AUTH_TOKEN"
_BIRD_CLI = "bird"
_TWEET = "tweet"
_AUTHOR_KEY = "author"
_USER = fields.USER
_JSON_FLAG = choices.FLAG_JSON

_TWEET_URL_RE = re.compile(r"(?:twitter\.com|x\.com)/(@?\w+)/status/(\d+)", re.IGNORECASE)
_TWEET_ID_RE = re.compile(r"^\d+$")


def _fxtwitter_fetch(screen_name: str, tweet_id: str) -> dict:
    """Fetch a single tweet via the FxTwitter public proxy (no auth required)."""
    url = f"{_FXTW_API}/{screen_name}/status/{tweet_id}"
    req = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode())
    except (HTTPError, URLError) as e:
        raise SystemExit(f"FxTwitter API error for {screen_name}/{tweet_id}: {e}") from e
    if data.get(fields.CODE) != HTTPStatus.OK or not data.get(_TWEET):
        raise SystemExit(
            f"FxTwitter returned {data.get(fields.CODE)}: {data.get(fields.MESSAGE)}. "
            "The tweet may be private, deleted, or the URL is wrong."
        )
    return data


def _parse_tweet_url(url_or_id: str) -> tuple[str, str]:
    """Return (screen_name, tweet_id) from a twitter.com/x.com URL or bare ID."""
    m = _TWEET_URL_RE.search(url_or_id)
    if m:
        return m.group(1).lstrip("@"), m.group(2)
    if _TWEET_ID_RE.match(url_or_id):
        raise SystemExit(
            "Please pass a full twitter.com or x.com URL (not just a tweet ID). "
            "Example: https://x.com/user/status/123456789"
        )
    raise SystemExit(
        f"Cannot parse tweet URL from {url_or_id!r}. "
        "Pass a full https://x.com/<user>/status/<id> URL."
    )


def _screen_name(author: dict | None) -> str:
    return (author or {}).get("screen_name") or "?"


def _format_fxtwitter(data: dict) -> str:
    """Render FxTwitter API response as clean markdown."""
    tweet = data.get(_TWEET) or {}
    author = tweet.get(_AUTHOR_KEY) or {}
    name = author.get(fields.NAME) or "?"
    handle = _screen_name(author)
    text = tweet.get(TEXT_KEY) or ""
    created = tweet.get("created_at") or ""
    likes = tweet.get("likes") or 0
    retweets = tweet.get("retweets") or 0
    views = tweet.get("views") or 0
    url = tweet.get("url") or ""

    lines = [
        f"# Tweet by @{handle}\n",
        f"**{name}** (@{handle})",
        f"Posted: {created}  ",
        f"URL: {url}\n",
        "---\n",
        text,
        "\n---\n",
        f"❤️ {likes}  🔁 {retweets}  👁 {views}",
    ]

    quoted = tweet.get("quote")
    if quoted:
        q_handle = _screen_name(quoted.get(_AUTHOR_KEY))
        q_text = quoted.get(TEXT_KEY) or ""
        lines += [f"\n\n> **Quoting @{q_handle}:**\n> {q_text}"]

    media = tweet.get("media") or {}
    photos = media.get("photos") or []
    videos = media.get("videos") or []
    if photos:
        lines += ["\n\n**Media:**"]
        for p in photos:
            lines.append(f"- ![photo]({p.get('url', '')})")
    if videos:
        for v in videos:
            lines.append(f"- 🎥 {v.get('url', '')}")

    return "\n".join(lines) + "\n"


def _run_bird(argv: list[str]) -> str:
    """Run the bird CLI and return its stdout."""
    result = subprocess.run(
        [_BIRD_CLI, *argv],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        raise SystemExit(f"bird CLI failed (rc={result.returncode}): {result.stderr.strip()}")
    return result.stdout.strip()


def _bird_tweet_to_md(raw: str, source_url: str) -> str:
    """Convert bird JSON or plain-text output to markdown."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return f"# Twitter / X\n\nSource: {source_url}\n\n{raw}\n"

    if isinstance(data, list):
        lines = [f"# Twitter results\n\nQuery: {source_url}\n\n---\n"]
        for item in data:
            handle = _screen_name(item.get(_AUTHOR_KEY) or item.get(_USER))
            text = item.get(TEXT_KEY) or item.get("full_text") or ""
            url = item.get("url") or ""
            lines.append(f"## @{handle}\n\n{text}\n\n_{url}_\n")
        return "\n".join(lines)

    handle = _screen_name(data.get(_AUTHOR_KEY) or data.get(_USER))
    text = data.get(TEXT_KEY) or data.get("full_text") or ""
    url = data.get("url") or source_url
    return f"# Tweet by @{handle}\n\nURL: {url}\n\n---\n\n{text}\n"


def _arg_parser() -> ArgumentParser:
    p = ArgumentParser(prog="llm-wiki ingest twitter")
    p.add_argument(
        "url_or_query",
        nargs="?",
        help="Tweet URL / ID, or search query (with --search), or @handle (with --user)",
    )
    p.add_argument("--search", metavar="QUERY", help="Search tweets for QUERY")
    p.add_argument("--user", metavar="HANDLE", help="Fetch user timeline (@handle)")
    p.add_argument(LIMIT_FLAG, type=int, default=20, help="Max results (search/timeline)")
    p.add_argument("--thread", action=STORE_TRUE, help="Fetch full thread (bird CLI only)")
    p.add_argument(OUT_FLAG, type=Path)
    return p


def _save(vault: Path, dest: Path, markdown: str) -> IngestResult:
    write_document(dest, markdown)
    return IngestResult(dest, wrote_message(vault, dest))


class TwitterAdapter(Adapter):
    """
    Fetch tweets, threads, or search results into raw/.

    Priority:
      1. bird CLI  (npm install -g @steipete/bird + TWITTER_AUTH_TOKEN) — threads, search, timeline
      2. FxTwitter public API — zero config, public tweet URLs only

    Install bird:  npm install -g @steipete/bird
    Auth:          export TWITTER_AUTH_TOKEN=<your_browser_auth_token>
    Get token:     Twitter → DevTools → Application → Cookies → auth_token
    """

    id: ClassVar[str] = _ADAPTER_ID
    label: ClassVar[str] = (
        "Fetch tweet/thread (bird CLI preferred, FxTwitter API fallback — "
        "zero config for public tweets)"
    )
    META: ClassVar[AdapterMeta] = AdapterMeta(
        api_key_env=_TOKEN_ENV,
        setup_hint=(
            "Get auth_token cookie from browser DevTools -> Application -> Cookies -> "
            "auth_token  |  Install: npm install -g @steipete/bird  |  "
            "Zero-config for public tweets (no token needed)"
        ),
    )
    CONFIG_SCHEMA: ClassVar[dict[str, Any]] = {
        "prefer_cli": True,
    }

    @classmethod
    def setup_checks(cls, cfg_slice: dict[str, Any]) -> list[str]:
        import os

        env_name = api_key_env_name(cfg_slice, cls.META.api_key_env or _TOKEN_ENV)
        has_cli = bool(shutil.which(_BIRD_CLI))
        has_token = bool(os.environ.get(env_name))
        if not has_cli:
            return [
                "Optional: npm install -g @steipete/bird for threads/search/timeline "
                "(FxTwitter API works zero-config for basic public tweets)"
            ]
        if not has_token:
            return [f"Set {env_name} to enable bird CLI auth (timeline/bookmarks require it)"]
        return []

    def run(self, vault: Path, cfg: dict[str, Any], argv: list[str]) -> IngestResult:
        import os

        slice_ = (cfg.get(INTEGRATIONS_KEY) or {}).get(_ADAPTER_ID) or {}
        prefer_cli = slice_.get("prefer_cli", True)
        has_cli = bool(shutil.which(_BIRD_CLI))

        p = _arg_parser()
        ns = p.parse_args(argv)

        if ns.search:
            return self._run_search(vault, ns, has_cli and prefer_cli)
        if ns.user:
            return self._run_user(vault, ns, has_cli and prefer_cli)
        if not ns.url_or_query:
            p.error("Provide a tweet URL/ID, --search QUERY, or --user @handle")
        return self._run_tweet(vault, ns, has_cli and prefer_cli, os.environ.get(_TOKEN_ENV, ""))

    def _run_tweet(self, vault: Path, ns: Any, use_cli: bool, token: str) -> IngestResult:
        url = ns.url_or_query
        out_name = re.sub(r"[^a-z0-9_-]", "_", url.lower())[:60]
        dest = raw_destination(vault, ns.out or Path(f"twitter/{out_name}.md"))
        dest.parent.mkdir(parents=True, exist_ok=True)

        if use_cli and ns.thread:
            raw = _run_bird(["thread", url])
            md = _bird_tweet_to_md(raw, url)
        elif use_cli and token:
            raw = _run_bird([_TWEET, url])
            md = _bird_tweet_to_md(raw, url)
        else:
            screen_name, tweet_id = _parse_tweet_url(url)
            data = _fxtwitter_fetch(screen_name, tweet_id)
            md = _format_fxtwitter(data)

        return _save(vault, dest, md)

    def _run_search(self, vault: Path, ns: Any, use_cli: bool) -> IngestResult:
        if not use_cli:
            raise SystemExit(
                "Twitter search requires bird CLI. "
                "Install: npm install -g @steipete/bird && export TWITTER_AUTH_TOKEN=<token>"
            )
        query = ns.search
        raw = _run_bird(["search", query, LIMIT_FLAG, str(ns.limit), _JSON_FLAG])
        md = _bird_tweet_to_md(raw, f'search: "{query}"')
        slug = re.sub(r"[^a-z0-9_-]", "_", query.lower())[:50]
        dest = raw_destination(vault, ns.out or Path(f"twitter/search_{slug}.md"))
        return _save(vault, dest, md)

    def _run_user(self, vault: Path, ns: Any, use_cli: bool) -> IngestResult:
        if not use_cli:
            raise SystemExit(
                "Twitter user timeline requires bird CLI. "
                "Install: npm install -g @steipete/bird && export TWITTER_AUTH_TOKEN=<token>"
            )
        handle = ns.user.lstrip("@")
        raw = _run_bird([_USER, handle, LIMIT_FLAG, str(ns.limit), _JSON_FLAG])
        md = _bird_tweet_to_md(raw, f"@{handle} timeline")
        dest = raw_destination(vault, ns.out or Path(f"twitter/{handle}_timeline.md"))
        return _save(vault, dest, md)
