from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar


@dataclass
class IngestResult:
    output_path: Path
    message: str
    commit_body: str | None = None


@dataclass(frozen=True)
class AdapterMeta:
    """Adapter-owned metadata the integrations wizard and `set-key` consume.

    This used to live in ``CONFIG_SCHEMA`` as free-form documentation that nothing
    read, while the CLI kept a hand-maintained shadow copy of the same facts in two
    id-keyed dicts. The copies drifted: ``pdf`` declared ANTHROPIC_API_KEY but was
    absent from the CLI map, so ``integrations set-key pdf`` failed; ``playwright``
    had a hint but no env entry.

    ``api_key_env is None`` means "this adapter needs no key" — explicit, rather
    than the old ``""`` sentinel that was indistinguishable from "adapter unknown".
    """

    api_key_env: str | None = None
    setup_hint: str = ""
    requires: tuple[str, ...] = ()
    notes: str = ""


class Adapter(ABC):
    id: ClassVar[str] = "base"
    label: ClassVar[str] = "Base"
    #: Adapter-owned metadata (keys, hints, prerequisites) — see AdapterMeta.
    META: ClassVar[AdapterMeta] = AdapterMeta()
    #: Runtime *value* defaults merged under the user's ``integrations.<id>`` slice
    #: by ``ingest.config.integration_config``. Documentation belongs in META.
    CONFIG_SCHEMA: ClassVar[dict[str, Any]] = {}

    @abstractmethod
    def run(self, vault: Path, cfg: dict[str, Any], argv: list[str]) -> IngestResult:
        raise NotImplementedError

    @classmethod
    def setup_checks(cls, cfg_slice: dict[str, Any]) -> list[str]:
        return []
