"""MCP Tools for Model Catalog operations."""

from typing import TYPE_CHECKING, Any

from mcp.server.fastmcp import FastMCP

from rhoai_mcp.domains.catalog.client import ModelCatalogClient

if TYPE_CHECKING:
    from rhoai_mcp.server import RHOAIServer


def register_tools(mcp: FastMCP, server: "RHOAIServer") -> None:
    """Register model catalog tools with the MCP server."""

    @mcp.tool()
    def list_models_from_catalog() -> list[dict[str, Any]]:
        """List all models available in the RHOAI Model Catalog.

        Retrieves the list of models from the model-catalog pod in the
        rhoai-model-registries namespace. This includes foundation models,
        pre-trained models, and other AI/ML models available for deployment.

        Returns:
            List of model information including name, display name, description,
            provider, task type, and tags.
        """
        client = ModelCatalogClient(server.k8s)
        models = client.list_models()
        return [
            {
                "name": m.name,
                "catalog": m.catalog,
                "display_name": m.display_name,
                "description": m.description,
                "provider": m.provider,
                "task": m.task,
                "tags": m.tags,
                "license": m.license,
                "size": m.size,
            }
            for m in models
        ]

    @mcp.tool()
    def get_model_catalog_names() -> list[str]:
        """Get just the names of all models in the Model Catalog.

        Returns a simple list of model names for quick reference.

        Returns:
            List of model names available in the catalog.
        """
        client = ModelCatalogClient(server.k8s)
        return client.get_model_names()

    @mcp.tool()
    def get_model_from_catalog(name: str) -> dict[str, Any]:
        """Get detailed information about a specific model from the catalog.

        Args:
            name: The name of the model to look up.

        Returns:
            Detailed model information including all available metadata,
            or an error if the model is not found.
        """
        client = ModelCatalogClient(server.k8s)
        model = client.get_model(name)
        if model is None:
            return {"error": f"Model '{name}' not found in catalog"}

        result = {
            "name": model.name,
            "catalog": model.catalog,
            "display_name": model.display_name,
            "description": model.description,
            "provider": model.provider,
            "task": model.task,
            "tags": model.tags,
            "license": model.license,
            "size": model.size,
        }
        # Include raw data for additional fields
        if model.raw_data:
            result["raw_data"] = model.raw_data

        return result

    @mcp.tool()
    def search_model_catalog(
        query: str | None = None,
        provider: str | None = None,
        task: str | None = None,
    ) -> list[dict[str, Any]]:
        """Search for models in the catalog by various criteria.

        Args:
            query: Search text to match in name, display name, or description.
            provider: Filter by model provider/vendor (e.g., "Red Hat", "Meta").
            task: Filter by task type (e.g., "text-generation", "embedding").

        Returns:
            List of matching models with their information.
        """
        client = ModelCatalogClient(server.k8s)
        models = client.search_models(query=query, provider=provider, task=task)
        return [
            {
                "name": m.name,
                "catalog": m.catalog,
                "display_name": m.display_name,
                "description": m.description,
                "provider": m.provider,
                "task": m.task,
                "tags": m.tags,
            }
            for m in models
        ]
