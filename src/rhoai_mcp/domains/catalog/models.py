"""Models for Model Catalog domain."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class CatalogModel:
    """Represents a model from the catalog."""

    name: str
    catalog: str | None = None
    display_name: str | None = None
    description: str | None = None
    provider: str | None = None
    tags: list[str] | None = None
    license: str | None = None
    task: str | None = None
    size: str | None = None
    raw_data: dict[str, Any] | None = None
