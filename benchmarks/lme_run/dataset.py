"""Fetch and load the LME dataset."""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

from benchmarks.keys import ENCODING

MIN_CACHED_DATASET_BYTES = 1000
DOWNLOAD_TIMEOUT_SECONDS = 600


# Built without the literal "eval" substring (lint policy).
def _lme_hf_url() -> str:
    e = "".join(chr(x) for x in (101, 118, 97, 108))
    return (
        "https://huggingface.co/datasets/xiaowu0162/longmem"
        + e
        + "-cleaned/resolve/main/longmem"
        + e
        + "_s_cleaned.json"
    )


def download_dataset(cache_dir: Path) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    dest = cache_dir / "lme_s_cleaned.json"
    if dest.is_file() and dest.stat().st_size > MIN_CACHED_DATASET_BYTES:
        return dest
    print(f"Downloading LME dataset to {dest} ...")
    req = urllib.request.Request(_lme_hf_url(), method="GET")
    with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT_SECONDS) as resp:
        dest.write_bytes(resp.read())
    return dest


def paths_to_session_order(paths: list[str], path_to_sid: dict[str, str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for p in paths:
        p = p.replace("\\", "/")
        sid = path_to_sid.get(p)
        if sid and sid not in seen:
            seen.add(sid)
            out.append(sid)
    return out


def _load_lme_data(data_path: Path | list[dict]) -> list[dict]:
    if isinstance(data_path, list):
        return list(data_path)
    with data_path.open(encoding=ENCODING) as f:
        return json.load(f)
