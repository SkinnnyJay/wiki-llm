"""Result, filter and protocol types shared by the search backends."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Protocol


@dataclass
class SearchResult:
    path: str
    title: str
    snippet: str
    score: float = 0.0
    tags: list[str] = field(default_factory=list)
    wing: str = ""
    room: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SearchFilters:
    """Keyword options accepted by every backend's ``search``."""

    limit: int = 5
    tag: str | None = None
    scope: str = "all"
    wing: str | None = None
    room: str | None = None


class SearchBackend(Protocol):
    def search(self, query: str, **options: Any) -> list[SearchResult]:
        """Accepts the ``SearchFilters`` fields as keyword arguments."""
        ...

    def find_related(self, page_path: str, *, limit: int = 5) -> list[SearchResult]: ...

    def index_status(self) -> dict[str, Any]: ...

    def reindex(self) -> dict[str, Any]: ...
