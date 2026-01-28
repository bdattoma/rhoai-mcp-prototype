"""Catalog domain - Model Catalog management."""

from rhoai_mcp.domains.catalog.client import ModelCatalogClient
from rhoai_mcp.domains.catalog.models import CatalogModel

__all__ = [
    "CatalogModel",
    "ModelCatalogClient",
]
